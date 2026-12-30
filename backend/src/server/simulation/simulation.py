from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Callable
import math


from src.server.models.enums import (
    DEFAULT_DISTANCE,
    ActionType,
    Actor,
    Comparison,
    DamageSubType,
    DamageType,
    EffectType,
    RuleActionType,
    Stat,
    StatusType,
    Target,
    Trigger,
    TICK_SECONDS,
    TICKRATE,
    to_ticks
)
from src.server.models.missile import Missile
from src.server.models.request import Action, SetupResponse, SideSetup, V1Response
from src.server.models.result import (ActionTiming, BuffInterval, EffectResult, Origin, SimulationWarning, StatusInterval,
                                      TickEvent)
from src.server.models.rule import (
    ApplyBuffAction, Condition, DamageAction, DamageProps, HealAction, HealProps, RemoveBuffAction,
    ResetAttackAction, Rule, RuleAction, ShieldAction, ShieldProps, StatusAction, StatusProps, SummonAction,
    AttackAction, AttackProps, CleanseAction, ExecuteAction, LockAction, PayCostAction,
    ApplyBuffProps, ModifyCooldownAction, RemoveBuffProps, ToggleBuffAction
)
from src.server.simulation.character import SUMMONER_SLOTS, Character
from src.server.simulation.buff_instance import BuffInstance
from src.server.simulation.components import (
    ProcessedCostProperties,
    ProcessedDamageProperties,
    ProcessedHealProperties,
    ProcessedShieldProperties,
    ProcessedStatusProperties,
    QueueComponent
)
from src.server.simulation.events import (
    AttackLaunch, BuffEnd, BuffTick, ChannelEnd, DashEnd, PetAttackDue, PetExpire, RuleEvent
)
from src.server.simulation.exceptions import ComboError, DataError, NotSupportedError, describe, located
from src.server.simulation.formula import FormulaContext, evaluate_formula, is_equal
from src.server.simulation.pet import PetCharacter

QueueEntry = RuleEvent | AttackLaunch | BuffEnd | BuffTick | ChannelEnd | DashEnd | PetAttackDue | PetExpire

# A blinded attack misses: no damage, so no on-hit or on-get-hit either (on-attack effects still fire at the launch).
MISSED_ATTACK = Rule(actions=[])
ATTACK_TRIGGERS = {Trigger.ON_ATTACK_START, Trigger.ON_ATTACK}

# Statuses that are crowd control; Grievous Wounds and untargetability aren't.
CROWD_CONTROL = set(StatusType) - {StatusType.GRIEVOUS_WOUNDS, StatusType.UNTARGETABLE, StatusType.INVULNERABLE, StatusType.REPLACE}
# What a CC landing meanwhile interrupts (wiki, Crowd_control and Channel; measured 16.23: Alistar Q against Karthus'
# attack and R). A cast time goes through every CC (Lux Q and R against Alistar Q and Soraka E), and so does what
# follows it: Tristana W stunned during its cast still jumps.
# Taunt and berserk force an attack on the source, which in a 1v1 is the target anyway.
WINDUP_BREAKERS = {StatusType.AIRBORNE, StatusType.STUN, StatusType.SUSPENSION, StatusType.SUPPRESSION, StatusType.STASIS,
                   StatusType.SLEEP, StatusType.POLYMORPH, StatusType.DISARM, StatusType.CHARM, StatusType.FLEE}
UNCANCELLABLE_WINDUP_BREAKERS = {StatusType.POLYMORPH}
CHANNEL_BREAKERS = {StatusType.AIRBORNE, StatusType.STUN, StatusType.SUSPENSION, StatusType.SUPPRESSION, StatusType.STASIS,
                    StatusType.SLEEP, StatusType.SILENCE, StatusType.POLYMORPH, StatusType.TAUNT, StatusType.BERSERK,
                    StatusType.CHARM, StatusType.FLEE}
# Root and polymorph stop only a few dashes (Akshan E, Camille W, ...), not modelled.
DASH_BREAKERS = {StatusType.AIRBORNE}
# A spell shield blocks every instance of one cast that lands this soon after the first (the wiki's estimate).
SPELL_SHIELD_WINDOW = 0.1


def travel_time(distance: float, speed: float, acceleration: float = 0, max_speed: float = 0, min_speed: float = 0) -> float:
    """Seconds a missile needs; it speeds up until max_speed (Veigar R: 500 -> 4000 units/s) or slows down until
    min_speed (Ahri Q: 2500 -> 400 units/s)."""
    if min(speed, max_speed, min_speed) < 0:
        raise DataError(f"Missile speeds can't be negative (speed {speed}, max_speed {max_speed}, min_speed {min_speed})")
    if math.isinf(speed) or math.isinf(acceleration):
        return 0
    if acceleration == 0:
        return distance / speed if speed > 0 else 0
    if acceleration > 0 and 0 < max_speed < speed:
        raise DataError(f"max_speed {max_speed} is below the start speed {speed}")
    if acceleration < 0 and min_speed > speed:
        raise DataError(f"min_speed {min_speed} is above the start speed {speed}")
    limit = max_speed if acceleration > 0 else min_speed
    if acceleration < 0 or limit > 0:
        change_time = (limit - speed) / acceleration
        change_distance = (speed + limit) / 2 * change_time
        if change_distance < distance:
            if limit == 0:
                raise DataError(f"The missile stops after {change_distance:g} units, before the target at {distance:g}")
            return change_time + (distance - change_distance) / limit
    # distance = speed * t + acceleration * t² / 2, solved for t (the first time, when decelerating). A target exactly
    # at the stopping distance leaves float noise below 0 under the root.
    return (-speed + math.sqrt(max(speed ** 2 + 2 * acceleration * distance, 0))) / acceleration


def hit_distance(distance: float, caster_radius: float) -> float:
    """How far a missile flies from the caster's center until its center touches the target's hitbox. `distance` is
    edge to edge like attack range, so the target's radius cancels out. The missile's width doesn't count (measured
    with Ahri Q, decisions "Distance and hitboxes")."""
    return distance + caster_radius


def return_distance(distance: float, caster_radius: float, target_radius: float, turn_at: float) -> float:
    """How far a returning missile flies from its turning point until its center touches the far side of the target's
    hitbox; 0 if the target reaches past the turning point."""
    return max(turn_at - (distance + caster_radius + 2 * target_radius), 0)


def missile_travel_time(distance: float, missile: Missile) -> float:
    if missile.movement not in Missile.SIMULATED:
        raise NotSupportedError(f"Missiles with {missile.movement} can't be simulated; use the rule's speed or delay")
    if missile.travel_time is not None:
        return missile.travel_time
    return travel_time(distance, missile.speed, missile.acceleration, missile.max_speed, missile.min_speed)

# Effects without an end (rank 5 Purge) would keep the simulation running forever.
MAX_SECONDS_AFTER_LAST_ACTION = 60
# The longest an action may wait (delay, cooldown, resource); summoner spell cooldowns reach about 360 s.
MAX_WAIT_SECONDS = 600
# Rules that trigger each other without a delay never leave their tick; real chains stay far below this.
MAX_RULE_EVENTS_PER_TICK = 1000


@dataclass
class Windup:
    """A champion's attack between its start and its launch; a CC landing meanwhile cancels it."""
    cast: int
    start: int
    launch: int
    uncancellable: bool
    restart: tuple[int | None, Action] | None  # the combo action that starts over after the CC; None once the lane moved on


@dataclass(eq=False)
class Turn:
    """A champion's next action while it waits for its start (one lane per champion)."""
    index: int | None
    action: Action  # as requested: its key resolves anew while it waits, a buff can swap the ability
    earliest: int  # its delay after the end of the champion's previous action
    horizon: int
    candidate: float = 0  # where the search for its start goes on, later after its stage conditions failed
    conditions_failed: bool = False
    resolved: Action | None = None
    ready: float = 0


class Simulation():
    def __init__(self, blue: Character, red: Character, distance: float = DEFAULT_DISTANCE,
                 enforce_stage_conditions: bool = True, record_stats: bool = True):
        self.tick: int = 0
        # False for the data checks' dry run: a stage is cast even if its conditions fail, so its rules still run.
        self.enforce_stage_conditions: bool = enforce_stage_conditions
        self.distance: float = distance
        self.queue: dict[int, list[QueueEntry]] = defaultdict(list)
        self.effect_list: list[TickEvent] = []
        self.last_action_tick: int = 0
        # Per champion: the end of its previous action (its start if the windup can be cancelled); the next delay counts from it.
        self.lane_ticks: dict[Actor, int] = {Actor.BLUE: 0, Actor.RED: 0}
        # Per champion: the start and slot of its previous action; the delay of an action usable during casts counts from it.
        self.lane_casts: dict[Actor, tuple[int, ActionType]] = {}
        # The previous action's channel: slots it doesn't allow count from its end (or break) instead.
        self.lane_channels: dict[Actor, ChannelEnd] = {}
        self.deaths: dict[Actor, int] = {}
        self.casts: int = 0
        # (owner, slot, cast instance, target) -> tick from which the slot's gated rules may trigger again for that cast (cast_cooldown)
        self.cast_gates: dict[tuple, float] = {}
        self.attack_factors: dict[int, float] = {}  # cast instance of an Attack action -> its on_hit_factor
        self.spell_blocks: dict[tuple[Actor, ActionType, int], int] = {}  # (bearer, slot, cast instance) -> tick its block window ends
        # What a CC can still interrupt, per champion, and the lanes an interrupt changed since the last turn.
        self.windups: dict[Actor, Windup] = {}
        self.channels: dict[Actor, ChannelEnd] = {}
        self.dashes: dict[Actor, DashEnd] = {}
        self.restarts: dict[Actor, tuple[int | None, Action]] = {}
        self.lane_changes: set[Actor] = set()
        self.rule_events_in_tick: tuple[int, int] = (0, 0)  # (tick, rule events run in it so far)
        # For the timeline: the actions by cast instance, each slot's last action, and the buffs seen so far.
        self.action_timings: dict[int, ActionTiming] = {}
        self.last_actions: dict[tuple[Actor, ActionType], ActionTiming] = {}
        self.buff_intervals: list[BuffInterval] = []
        self.open_buffs: dict[tuple[Actor, str], tuple[BuffInstance, BuffInterval]] = {}
        self.actors: dict[Actor, Character] = {
            Actor.BLUE: blue,
            Actor.RED: red
        }
        for character in self.actors.values():
            character.distance = distance
            character.center_distance = distance + blue.gameplay_radius + red.gameplay_radius
            character.flight_distance = hit_distance(distance, character.gameplay_radius)
            character.recording_stats = record_stats  # off where only errors count: a snapshot reads every stat



    def do_combo(self, combo: list[Action]) -> V1Response:
        self._start()
        self._record_stats(0)
        self._run_actions(list(enumerate(combo)))
        self._process_remaining_queue()
        for (actor, slot), timing in self.last_actions.items():
            timing.cooldown_ready = self._cooldown_ready(actor, slot)
        return V1Response(
            tick_rate=TICKRATE,
            damage=round(self.actors[Actor.RED].damage_taken),
            ticks=max(self.tick, *self.lane_ticks.values()),
            last_action_tick=self.last_action_tick,
            deaths=self.deaths,
            effect_list=self.effect_list,
            warnings=self._warnings(),
            actions=list(self.action_timings.values()),
            statuses=self._status_intervals(),
            buffs=self.buff_intervals,
            stats=[snapshot for character in self.actors.values() for snapshot in character.stat_log],
        )


    def health_left(self) -> dict[Actor, float]:
        """Each champion's health and shields once the fight ended; negative after a death (the overkill)."""
        return {actor: self.actors[actor].current_hp + self.actors[actor].shield_total(self.tick)
                for actor in (Actor.BLUE, Actor.RED)}


    def setup_info(self) -> SetupResponse:
        """What the setup panel shows before a combo: the stats once the start rules ran, and the inputs' bounds."""
        actors = self.started()
        sides = {actor: SideSetup(stats=character.main_stats(), base=character.base_stats(), inputs=character.scenario_inputs())
                 for actor, character in actors.items()}
        return SetupResponse(blue=sides[Actor.BLUE], red=sides[Actor.RED])


    def started(self) -> dict[Actor, Character]:
        """The characters once the start rules ran (stat shards, start buffs), as the setup panel shows them."""
        self._start()
        self._process_queue()
        return self.actors


    def _cooldown_ready(self, actor: Actor, slot: ActionType) -> int | None:
        ready = self.actors[actor].cooldown_end(slot)
        return None if math.isinf(ready) else int(ready)


    def _status_intervals(self) -> list[StatusInterval]:
        return [StatusInterval(bearer=actor, type_=record.type_, start=record.start, end=record.end, strength=record.strength,
                               source=record.source, origin=record.origin)
                for actor, character in self.actors.items() for record in character.status_log]


    def _record_buffs(self, tick: int) -> None:
        """Compares the active buffs with the last look, so every way a buff starts, stacks or ends shows the same way."""
        seen = set()
        for actor, character in self.actors.items():
            for name, instance in character.active_buffs.items():
                key = (actor, name)
                seen.add(key)
                known = self.open_buffs.get(key)
                if known and known[0] is instance:
                    if known[1].stacks[-1][1] != instance.stacks:
                        known[1].stacks.append((tick, instance.stacks))
                    continue
                if known:
                    known[1].end = tick
                interval = BuffInterval(bearer=actor, name=name, source=self._actor_of(instance.source),
                                        origin=instance.source.origin(instance.slot, name), start=tick, end=None,
                                        stacks=[(tick, instance.stacks)])
                self.buff_intervals.append(interval)
                self.open_buffs[key] = (instance, interval)
        for key in set(self.open_buffs) - seen:
            self.open_buffs.pop(key)[1].end = tick


    def _record_stats(self, tick: int) -> None:
        for actor, character in self.actors.items():
            character.record_stats(actor, tick)


    def _warnings(self) -> list[SimulationWarning]:
        warnings = []
        for actor, character in self.actors.items():
            effect = "was left out" if character.require_validated else "ran as a draft"
            warnings += [SimulationWarning(actor=actor, origin=origin,
                                           message=f"{character.name} {describe(origin)} is not validated yet and {effect}")
                         for origin in character.unvalidated_parts()]
        return warnings


    def do_action(self, action: Action, index: int | None = None) -> None:
        self._run_actions([(index, action)])


    def _run_actions(self, actions: list[tuple[int | None, Action]]) -> None:
        """Each champion's actions run in their order, and both champions act at the same time: the action that can start
        first goes next, ties in list order. A cast only locks its own caster, so the enemy can act during it."""
        for index, action in actions:
            with self._locating(index, action):
                self._check_actor(action.actor)
        pending = list(actions)
        turns: dict[Actor, Turn] = {}
        # An attack whose windup a CC can still cancel starts over, even as the last action.
        while pending or self.restarts or any(windup.restart for windup in self.windups.values()):
            self._follow_interrupts(pending, turns)
            if not pending:
                self._process_tick(self._advance_to_queue())
                continue
            for index, action in pending:
                if action.actor not in turns:
                    turns[action.actor] = self._new_turn(index, action)
            turn = self._next_turn([turns[actor] for actor in dict.fromkeys(action.actor for _, action in pending)])
            if turn is None:
                continue
            with self._locating(turn.index, turn.resolved):
                self._check_target(turn.resolved)
                self._cast(turn.resolved, requested=(turn.index, turn.action), earliest=turn.earliest)
            pending.remove(next(entry for entry in pending if entry[1] is turn.action))
            del turns[turn.action.actor]
            for waiting in turns.values():
                waiting.candidate = waiting.earliest  # the cast changed the state: its stage conditions get a new chance


    def _follow_interrupts(self, pending: list[tuple[int | None, Action]], turns: dict[Actor, Turn]) -> None:
        """A cancelled attack starts over after the CC (no delay), and a broken channel lets the next action come sooner:
        the champion's turn is planned anew."""
        for actor in self.lane_changes:
            turns.pop(actor, None)
        self.lane_changes.clear()
        for actor, (index, action) in self.restarts.items():
            position = next((i for i, (_, other) in enumerate(pending) if other.actor == actor), len(pending))
            pending.insert(position, (index, action.copy(update={"delay": 0})))
        self.restarts.clear()


    def _advance_to_queue(self) -> int:
        q_tick = min(self.queue)
        self.tick = max(self.tick, q_tick)
        return q_tick


    @contextmanager
    def _locating(self, index: int | None, action: Action):
        try:
            yield
        except Exception as error:
            character = self.actors.get(action.actor)
            raise located(error, phase="cast", action_index=index, action_type=action.action_type, actor=action.actor,
                          champion=character.name if character else None)


    def _new_turn(self, index: int | None, action: Action) -> Turn:
        lane_tick = self._lane_tick(action)
        earliest = lane_tick + to_ticks(action.delay)
        return Turn(index, action, earliest, horizon=lane_tick + to_ticks(MAX_WAIT_SECONDS), candidate=earliest)


    def _lane_tick(self, action: Action) -> int:
        character, channel = self.actors[action.actor], self.lane_channels.get(action.actor)
        slot = character.resolve_slot(action.action_type)
        if channel is not None and not character.slot_matches(slot, channel.exceptions):
            return channel.end
        if action.actor in self.lane_casts:
            cast_start, casting = self.lane_casts[action.actor]
            if character.usable_during_cast(slot, casting, cast_start):
                return cast_start
        return self.lane_ticks[action.actor]


    def _check_actor(self, actor: Actor) -> None:
        # Pets act on their own (their attacks), a combo only commands the champions.
        if actor not in (Actor.BLUE, Actor.RED):
            raise ComboError(f"Only the champions 'blue' and 'red' can act, not '{actor}'")


    def _check_target(self, action: Action) -> None:
        # Checked after the wait: a pet summoned meanwhile can be the target. An own target is fine (Annie E shields an ally).
        if action.target not in self.actors or self._is_gone(action.target):
            raise ComboError(f"Target '{action.target}' is not in the fight")


    def _next_turn(self, turns: list[Turn]) -> Turn | None:
        """Runs the queue up to the first tick one of the turns can start, and returns that turn with the clock set there.
        None if an interrupt changed a lane meanwhile, so the turns have to be planned anew."""
        while True:
            self._process_queue()
            if self.lane_changes:
                return None
            for turn in turns:
                with self._locating(turn.index, turn.action):
                    self._find_start(turn)
            bounds = [min(turn.ready, turn.horizon) for turn in turns]
            # Events before a start can still change it, e.g. the hit that consumes Tumble starts Q's cooldown.
            # An endless buff queues events forever (rank 5 Purge), so every wait stops at the horizon.
            if self.queue and min(self.queue) <= min(bounds):
                self._process_tick(self._advance_to_queue())
                continue
            turn = turns[bounds.index(min(bounds))]
            with self._locating(turn.index, turn.resolved):
                if self._starts(turn, others=[other for other in turns if other is not turn]):
                    return turn


    def _find_start(self, turn: Turn) -> None:
        character = self.actors[turn.action.actor]
        resolved = turn.action.copy(update={"action_type": character.resolve_slot(turn.action.action_type)})
        if turn.resolved is not None and resolved.action_type != turn.resolved.action_type:
            # A swap landed (Aphelios' Phase): the key's new weapon doesn't wait for the old one's cooldown or conditions.
            turn.candidate, turn.conditions_failed = turn.earliest, False
        turn.resolved = resolved
        self._check_slot(resolved)
        if turn.earliest > turn.horizon:
            raise ComboError(f"{resolved.action_type.value} would wait more than {MAX_WAIT_SECONDS} s")
        if math.isinf(turn.candidate):
            turn.ready = math.inf
            return
        # From `earliest` on, so a delay that pushes a recast past its window makes it a first cast.
        # From the clock on: a block that ended while waiting no longer shows in the state.
        turn.ready = character.check_action_delay(resolved.action_type, max(int(turn.candidate), self.tick))


    def _check_slot(self, action: Action) -> None:
        character = self.actors[action.actor]
        if action.action_type != ActionType.BA and action.action_type not in character.ability_dict | character.item_slots:
            raise ComboError(f"{character.name} has nothing in slot {action.action_type.value}")


    def _starts(self, turn: Turn, others: list[Turn]) -> bool:
        """Whether the turn starts at its ready tick; no queued event comes before it any more."""
        if turn.ready > turn.horizon:
            raise self._not_ready_error(turn.resolved, turn.ready, turn.conditions_failed)
        # The stage's conditions see the state of that tick (`remaining_<buff>`, regeneration).
        self.tick = int(turn.ready)
        self._set_clock(self.tick)
        if self._stage_conditions_hold(turn.resolved, self.tick):
            return True
        turn.conditions_failed = True
        chance = self._next_chance(turn.resolved, self.tick)
        if chance is None:
            if all(math.isinf(other.ready) for other in others):
                raise ComboError(f"{turn.resolved.action_type.value} can never be cast: its stage conditions never hold")
            chance = math.inf  # until the enemy's next action changes the state
        turn.candidate = chance
        return False


    @staticmethod
    def _not_ready_error(action: Action, ready: float, conditions_failed: bool) -> ComboError:
        name = action.action_type.value
        if math.isinf(ready) and not conditions_failed:
            return ComboError(f"{name} can never be used: a buff without an end blocks it or its cooldown waits for one")
        reason = " for its stage conditions" if conditions_failed else ""
        return ComboError(f"{name} would wait more than {MAX_WAIT_SECONDS} s{reason}")


    def _next_chance(self, action: Action, failed: int) -> int | None:
        """After the stage's conditions failed at `failed`: the next queued event may change the state, and a failed recast
        starts over as a first cast once its window has closed (Lee Sin's Q2 without a mark)."""
        chances = [min(self.queue)] if self.queue else []
        window = self.actors[action.actor].recast_window(action.action_type)
        if window is not None and failed <= window[1] < math.inf:
            chances.append(window[1] + 1)
        return min(chances, default=None)


    def _stage_conditions_hold(self, action: Action, tick: int) -> bool:
        stage = self.actors[action.actor].stage_at(action.action_type, tick)
        if stage is None or not stage.conditions or action.target not in self.actors:
            return True  # a missing target fails later with its own message
        # With the cast's per-cast inputs, like the stage's own rules.
        event = RuleEvent(rule=Rule(), slot=action.action_type, owner=action.actor, target=action.target,
                          values=dict(action.params))
        # Every condition is evaluated, so a broken formula fails even where it wouldn't decide anything.
        results = [self._holds(condition, event) for condition in stage.conditions]
        return all(results) or not self.enforce_stage_conditions


    def _start(self) -> None:
        for actor in list(self.actors):
            self._fire(Trigger.ON_START, actor, self._enemy_of(actor), ActionType.PASSIVE, self.tick)


    def _enemy_of(self, actor: Actor) -> Actor:
        # 1v1: the enemy is the champion of the other team.
        return Actor.RED if actor.team == Actor.BLUE else Actor.BLUE


    def _set_clock(self, tick: int) -> None:
        regenerated = []
        for actor, character in self.actors.items():
            character.current_tick = tick
            character.follow_max_hp()
            regenerated += character.regenerate(tick, actor)
        for regen_tick in sorted({regen_tick for regen_tick, _ in regenerated}):
            self.effect_list.append(TickEvent(tick=regen_tick, result=[result for t, result in regenerated if t == regen_tick]))


    def _cast(self, action: Action, requested: tuple[int | None, Action] | None = None, earliest: int | None = None) -> None:
        """`requested`: the combo's index and action, which an interrupted attack starts over with."""
        self._set_clock(self.tick)
        start = self.tick
        self.last_action_tick = start
        character = self.actors[action.actor]
        is_attack = action.action_type == ActionType.BA
        cast = self._new_cast()
        slot_key = (action.actor, action.action_type)
        if slot_key in self.last_actions:
            self.last_actions[slot_key].cooldown_ready = self._cooldown_ready(*slot_key)
        if is_attack:
            self._fire(Trigger.ON_ATTACK_START, action.actor, action.target, action.action_type, start, cast=cast,
                       crit=action.crit)
        elif character.counts_as_cast(action.action_type, start):
            # The cast event comes at the start of the cast time (Spellblade, Riven's Runic Blade).
            self._fire(Trigger.ON_CAST, action.actor, action.target, action.action_type, start, cast=cast)
        action_effect = character.do_action(action, start, self.actors.get(action.target))
        end = action_effect.tick
        queue = self._queue_hit if is_attack else self._queue_rule
        for rule_event in action_effect.rule_events:
            rule_event.cast = cast
            queue(rule_event, start if rule_event.rule.from_cast_start else end)
        if action_effect.dash:
            self._queue_stage_end(action_effect.dash, cast)
            self.dashes[action.actor] = action_effect.dash
        if action_effect.channel:
            self._queue_stage_end(action_effect.channel, cast)
            self.channels[action.actor] = action_effect.channel
        for name in action_effect.buff_ends:
            buff_end = character.active_buffs[name].end
            self.queue.setdefault(buff_end, []).append(BuffEnd(bearer=action.actor, buff=name, end=buff_end))
        if action.actor in self.windups:
            self.windups[action.actor].restart = None  # the lane moved on during a cancelable windup
        if is_attack:
            self._fire(Trigger.ON_ATTACK, action.actor, action.target, action.action_type, end, cast=cast, crit=action.crit)
            self.windups[action.actor] = Windup(cast, start, end, character.windup_uncancellable(), requested)
        # The clock stays at the start: only the caster waits for its cast time or windup, the enemy acts meanwhile.
        # Slots that cancel the windup may start right away, and the next delay counts from the start then.
        character.lock(end, action_effect.windup_cancel, casting=action.action_type)
        # An action during another cast time doesn't pull the lane back before that cast's end.
        self.lane_ticks[action.actor] = start if action_effect.windup_cancel else max(self.lane_ticks[action.actor], end)
        self.lane_casts[action.actor] = (start, action.action_type)
        self.lane_channels.pop(action.actor, None)
        if action_effect.channel:
            self.lane_channels[action.actor] = action_effect.channel
        timing = ActionTiming(index=requested[0] if requested else None, actor=action.actor, action_type=action.action_type,
                              stage=action_effect.stage, cast=cast,
                              earliest=start if earliest is None else earliest, start=start, end=end,
                              channel_end=action_effect.channel.end if action_effect.channel else None,
                              dash_end=action_effect.dash.end if action_effect.dash else None)
        self.action_timings[cast] = self.last_actions[slot_key] = timing
        self._record_buffs(start)
        self._record_stats(start)


    def _queue_stage_end(self, stage_end: DashEnd | ChannelEnd, cast: int) -> None:
        stage_end.cast = cast
        interrupt_events = stage_end.interrupt_events if isinstance(stage_end, ChannelEnd) else []
        for rule_event in stage_end.rule_events + interrupt_events:
            rule_event.cast = cast
        self.queue.setdefault(stage_end.end, []).append(stage_end)


    def _new_cast(self) -> int:
        self.casts += 1
        return self.casts


    def _fire(self, trigger: Trigger, actor: Actor, counterpart: Actor, source: ActionType, tick: int,
              values: dict[str, float] | None = None, cast: int | None = None, damage_factor: float = 1,
              crit: bool | None = None) -> None:
        events = self._triggered_events(trigger, actor, counterpart, source, crit=crit, values=values, cast=cast,
                                        damage_factor=damage_factor, attack=trigger in ATTACK_TRIGGERS)
        for event in events:
            self._queue_rule(event, tick)


    def _triggered_events(self, trigger: Trigger, actor: Actor, counterpart: Actor, source: ActionType,
                          crit: bool | None = None, values: dict[str, float] | None = None, cast: int | None = None,
                          damage_factor: float = 1, attack: bool = False) -> list[RuleEvent]:
        # Rules are collected before any of them runs, so a buff created by this event can't react to it.
        return [
            RuleEvent(rule=rule, slot=slot, owner=self._actor_of(owner), target=counterpart, bearer=actor if buff else None,
                      buff=buff, crit=crit, values=values or {}, cast=cast, damage_factor=damage_factor, attack=attack)
            for rule, slot, owner, buff in self.actors[actor].triggered_rules(trigger, source)
        ]


    def _on_hit_components(self, event: RuleEvent, components: list[QueueComponent], tick: int) -> list[QueueComponent]:
        # Basic damage applies on-hit effects (attacks, Purge's shots, later Ezreal Q), unless it is an on-hit effect itself
        # (Crippling Strike). They run together with the hit, so their formulas see the target before its damage (Mist's Edge).
        if event.rule.trigger in (Trigger.ON_HIT, Trigger.ON_GET_HIT):
            return []
        # The hit's source is the slot that made it: `ba` for basic attacks, the ability's slot for its `Attack` action.
        hits = {(component.target, component.cast, component.source) for component in components
                if component.type_ == EffectType.DAMAGE and DamageType.BASIC in component.props.tags}
        on_hit = []
        for target, cast, source in hits:
            factor = self.attack_factors.get(cast, 1)
            events = (self._triggered_events(Trigger.ON_HIT, event.owner, target, source, crit=event.crit, cast=cast,
                                             damage_factor=factor, attack=event.attack)
                      + self._triggered_events(Trigger.ON_GET_HIT, target, event.owner, source, cast=cast))
            for triggered in self._now_or_queued(events, tick):
                on_hit.extend(self._run_rule(triggered, tick))
        return on_hit


    def _fire_damage_triggers(self, results: list[EffectResult], tick: int) -> None:
        for result in results:
            if result.type_ != EffectType.DAMAGE:
                continue
            # Damage absorbed by a shield still counts as taken; an attack without damage (blind) does not.
            if result.raw > 0:
                values = self._damage_values(result)
                self._fire(Trigger.ON_DAMAGE_TAKEN, result.target, result.actor, result.source, tick, values, result.cast)
                # A pet's damage counts for its owner too (The Collector executes with Tibbers).
                dealer = self.actors[result.actor]
                dealers = [result.actor] if dealer.is_champion else [result.actor, self._actor_of(dealer.owner)]
                for actor in dealers:
                    self._fire(Trigger.ON_DAMAGE_DEALT, actor, result.target, result.source, tick, values, result.cast)


    def _fire_debuff(self, event: RuleEvent, target: Actor, tick: int, status: StatusType | None = None, dot: bool = False) -> None:
        if target.team == event.owner.team:
            return
        values = {"cc": int(status in CROWD_CONTROL), "dot": int(dot)}
        values |= {f"status_{kind.name.lower()}": int(kind == status) for kind in StatusType}
        self._fire(Trigger.ON_DEBUFF_DEALT, event.owner, target, event.slot, tick, values, event.cast)


    def _damage_values(self, result: EffectResult) -> dict[str, float]:
        """`damage`, `health_damage`, `dealer_champion`, the damage type and a 0/1 variable per tag (`tag_basic`, `tag_pet`, ...)."""
        values = {
            "damage": result.raw - result.mitigated,
            "health_damage": result.value,
            "dealer_champion": int(self.actors[result.actor].is_champion),
            "physical": int(result.damage_sub_type == DamageSubType.PHYSIC),
            "magic": int(result.damage_sub_type == DamageSubType.MAGIC),
            "true": int(result.damage_sub_type == DamageSubType.TRUE),
        }
        return values | {f"tag_{tag.name.lower()}": int(tag in result.dmg_tags) for tag in DamageType}


    def _fire_stack(self, buff: str, buff_rules: list[Rule], slot: ActionType, owner: Actor, bearer: Actor, tick: int,
                    cast: int | None) -> None:
        # on_stack has no counterpart, so the bearer is also the `target`.
        for rule in buff_rules:
            if rule.trigger == Trigger.ON_STACK:
                self._queue_rule(RuleEvent(rule=rule, slot=slot, owner=owner, target=bearer, bearer=bearer, buff=buff, cast=cast), tick)


    def _holds(self, condition: Condition, event: RuleEvent) -> bool:
        if condition.actor == Target.PET and self._pet_of(event.owner) is None:
            return False  # nothing to read while no pet is out ("Tibbers is alive")
        owner = self.actors[event.owner]
        context = self._context(event, event.target)
        # The key is read from the actor's point of view, the value is the owner's formula.
        actor = self._resolve_target(condition.actor, event)
        actor_view = replace(context, source=self.actors[actor], target=owner if actor != event.owner else context.target)
        key = evaluate_formula(condition.key, actor_view)
        value = evaluate_formula(condition.value, context)
        match condition.comparison:
            case Comparison.GT:
                return key > value
            case Comparison.LT:
                return key < value
            case Comparison.EQ:
                return is_equal(key, value)  # the same as `==` in a formula
            case Comparison.GE:
                return key >= value
            case Comparison.LE:
                return key <= value


    def _actor_of(self, character: Character) -> Actor:
        return next(actor for actor, candidate in self.actors.items() if candidate is character)


    def _queue_hit(self, hit: RuleEvent, launch: int) -> None:
        self.queue.setdefault(launch, []).append(AttackLaunch(hit=hit))


    def _launch(self, launch: AttackLaunch, q_tick: int) -> list[RuleEvent]:
        # Like on-attack, blind counts at the launch: one landing during the windup makes the attack miss.
        # So does the missile: a weapon swapped during the windup already fires (measured, Aphelios W).
        hit = launch.hit
        if hit.slot == ActionType.BA:
            hit = replace(hit, rule=self.actors[hit.owner].attack_rule(hit.rule.actions))
        if hit.owner in self.windups and self.windups[hit.owner].cast == hit.cast:
            del self.windups[hit.owner]
        if self.actors[hit.owner].is_blinded(q_tick):
            hit = replace(hit, rule=MISSED_ATTACK)
        try:
            return self._now_or_queued([hit], q_tick)  # the travel time: a missing or unsupported missile fails here
        except Exception as error:
            raise self._located_in_rule(error, hit, q_tick)


    def _queue_rule(self, event: RuleEvent, tick: int) -> None:
        for expanded in self._expanded(event):
            self.queue.setdefault(tick + self._delay_ticks(expanded), []).append(expanded)


    def _now_or_queued(self, events: list[RuleEvent], tick: int) -> list[RuleEvent]:
        """Events without a delay, which run in this tick; the delayed ones are queued."""
        now = []
        for event in (expanded for event in events for expanded in self._expanded(event)):
            delay = self._delay_ticks(event)
            if delay == 0:
                now.append(event)
            else:
                self.queue.setdefault(tick + delay, []).append(event)
        return now


    def _expanded(self, event: RuleEvent) -> list[RuleEvent]:
        if not event.rule.for_each or "each" in event.values:
            return [event]
        return [replace(event, values=event.values | {"each": value})
                for value in self.actors[event.owner].scenario.get(event.rule.for_each, [])]


    def _delay_ticks(self, event: RuleEvent) -> int:
        context = self._context(event, event.target)
        return to_ticks(evaluate_formula(event.rule.delay, context)) + to_ticks(self._flight_seconds(event, context))


    def _flight_seconds(self, event: RuleEvent, context: FormulaContext) -> float:
        """Every flight starts at the center of the owner's champion and ends at the enemy champion: only they have
        positions, so a pet flies from its owner."""
        rule, owner = event.rule, self.actors[event.owner]
        caster_radius = self.actors[event.owner.team].gameplay_radius
        if rule.missile is None:
            formulas = (rule.speed, rule.acceleration, rule.max_speed, rule.min_speed)
            return travel_time(hit_distance(self.distance, caster_radius), *(evaluate_formula(f, context) for f in formulas))
        outgoing = owner.missile(rule.missile)
        if rule.returning is None:
            return missile_travel_time(hit_distance(self.distance, caster_radius), outgoing)
        back = owner.missile(rule.returning.missile)
        turn_at = evaluate_formula(rule.returning.turn_at, context)
        target_radius = self.actors[self._enemy_of(event.owner)].gameplay_radius
        return (missile_travel_time(turn_at, outgoing)
                + missile_travel_time(return_distance(self.distance, caster_radius, target_radius, turn_at), back))


    def _run_rule(self, event: RuleEvent, tick: int) -> list[QueueComponent]:
        if self._is_gone(event.owner):
            return []  # e.g. an attack still in flight when the pet expires
        if event.rule.cancelled_by_block and self._cast_was_blocked(event):
            return []
        if not all(self._holds(condition, event) for condition in event.rule.conditions):
            return []
        if not self._passes_cast_gate(event, tick):
            return []
        components = []
        blocked: set[Actor] = set()  # bearers whose spell shield blocked this rule: its other actions on them are blocked too
        for action in event.rule.actions:
            components.extend(self._run_action(action, event, tick, blocked))
        return components


    def _passes_cast_gate(self, event: RuleEvent, tick: int) -> bool:
        if event.rule.cast_cooldown is None or event.cast is None:
            return True
        # The gate is per container: Electrocute's damage and debuff rules give one stack per cast together.
        key = (event.owner, event.slot, event.cast, event.target)
        if tick < self.cast_gates.get(key, -math.inf):
            return False
        seconds = evaluate_formula(event.rule.cast_cooldown, self._context(event, event.target))
        self.cast_gates[key] = math.inf if math.isinf(seconds) else tick + to_ticks(seconds)
        return True


    def _run_action(self, action: RuleAction, event: RuleEvent, tick: int, blocked: set[Actor]) -> list[QueueComponent]:
        owner = self.actors[event.owner]
        if getattr(action.props, "target", None) == Target.PET and self._pet_of(event.owner) is None:
            return []  # a rule for the pet while no pet is out
        if self._misses_untargetable(action, event, tick) or self._blocked_by_spell_shield(action, event, tick, blocked):
            return []
        match action:
            case DamageAction(props=props):
                return [self._damage(props, event)]
            case StatusAction(props=props):
                component = self._status(props, event)
                self._fire_debuff(event, component.target, tick, status=props.status)
                return [component]
            case HealAction(props=props):
                return [self._heal(props, event)]
            case ShieldAction(props=props):
                return [self._shield(props, event)]
            case ApplyBuffAction(props=props):
                source = self._buff_source(props.buff, event.owner)
                if source is None:
                    return []  # a pet's buff while no pet is out
                bearer = self._resolve_target(props.target, event)
                context = self._context(event, event.target)
                stacks = int(evaluate_formula(props.stacks, context))
                duration = evaluate_formula(props.duration, context) if props.duration is not None else None
                # The event's counterpart, for a buff that works only against it (`against_trigger`, Bone Plating).
                against = event.target if event.target != bearer else None
                instance = self.actors[bearer].apply_buff(props.buff, source, stacks, tick, event.cast, event.values, against,
                                                          duration)
                if instance.end is not None:
                    self.queue.setdefault(instance.end, []).append(BuffEnd(bearer=bearer, buff=props.buff, end=instance.end))
                self._schedule_interval(bearer, instance)
                if self._interval_seconds(instance) > 0:
                    self._fire_debuff(event, bearer, tick, dot=True)
                self._rescale_slowed_buffs(bearer, tick)
                self._fire_stack(props.buff, instance.definition.rules, instance.slot, self._actor_of(instance.source), bearer, tick, event.cast)
            case RemoveBuffAction(props=props):
                self._check_buff_known(props.buff)
                bearer = self.actors[self._resolve_target(props.target, event)]
                if props.stacks is None:
                    bearer.remove_buff(props.buff, tick)
                else:
                    bearer.remove_stacks(props.buff, int(evaluate_formula(props.stacks, self._context(event, event.target))), tick)
                    if props.buff in bearer.active_buffs:  # down to one stack, a decaying end becomes the last
                        self._schedule_interval(self._actor_of(bearer), bearer.active_buffs[props.buff])
                self._rescale_slowed_buffs(self._actor_of(bearer), tick)
            case PayCostAction(props=props):
                cost = ProcessedCostProperties(resource=props.resource, value=evaluate_formula(props.amount, self._context(event, event.owner)))
                return [QueueComponent(source=event.slot, actor=event.owner, target=event.owner, type_=EffectType.COST, props=cost, origin=self._origin(event))]
            case CleanseAction(props=props):
                bearer = self._resolve_target(props.target, event)
                self.actors[bearer].cleanse(props.statuses, props.buff_tags, tick)
                self._rescale_slowed_buffs(bearer, tick)
            case AttackAction(props=props):
                self._attack(props, event, tick)
            case ToggleBuffAction(props=props):
                bearer = self._resolve_target(props.target, event)
                if props.buff in self.actors[bearer].active_buffs:
                    return self._run_action(RemoveBuffAction(type_=RuleActionType.REMOVE_BUFF,
                                                             props=RemoveBuffProps(buff=props.buff, target=props.target)), event, tick, blocked)
                return self._run_action(ApplyBuffAction(type_=RuleActionType.APPLY_BUFF,
                                                        props=ApplyBuffProps(buff=props.buff, target=props.target)), event, tick, blocked)
            case ExecuteAction(props=props):
                target = self._resolve_target(props.target, event)
                execute = ProcessedDamageProperties(value=0, flat_pen=0, percent_pen=0, dmg_sub_type=DamageSubType.TRUE,
                                                    execute=True)
                return [QueueComponent(source=event.slot, actor=event.owner, target=target, type_=EffectType.DAMAGE,
                                       props=execute, origin=self._origin(event), cast=event.cast)]
            case LockAction(props=props):
                duration = to_ticks(evaluate_formula(props.duration, self._context(event, event.target)))
                owner.lock(tick + duration, set(props.exceptions))
            case ResetAttackAction():
                if isinstance(owner, PetCharacter):
                    self._reset_pet_attack(event.owner, tick)
                else:
                    owner.reset_attack(tick)
            case ModifyCooldownAction(props=props):
                context = self._context(event, event.target)
                at_most = evaluate_formula(props.at_most, context) if props.at_most else None
                owner.modify_cooldown(props.slot or event.slot, tick, evaluate_formula(props.amount, context), props.reset, at_most)
            case SummonAction(props=props):
                self._summon(props.pet, event.owner, tick, event.cast)
            case _:
                raise NotImplementedError(f"Action '{action.type_}' is not supported yet")
        return []


    def _check_buff_known(self, name: str) -> None:
        # Removing a buff that isn't active is fine; one that nobody defines is a typo.
        if not any(name in character.buff_definitions for character in self.actors.values()):
            raise DataError(f"Unknown buff '{name}'")


    def _target_and_context(self, target: Target, event: RuleEvent) -> tuple[Actor, FormulaContext]:
        actor = self._resolve_target(target, event)
        return actor, self._context(event, actor)


    def _context(self, event: RuleEvent, target: Actor) -> FormulaContext:
        # Inside a buff rule, `stacks` and `elapsed` belong to that buff on its bearer.
        bearer = self.actors[event.bearer] if event.bearer else None
        instance = bearer.active_buffs.get(event.buff) if bearer and event.buff else None
        stacks, elapsed = (instance.stacks, bearer.buff_elapsed(instance)) if instance else (0, 0.0)
        slot = event.formula_slot or event.slot
        context = self.actors[event.owner].formula_context(slot, target=self.actors[target], stacks=stacks, elapsed=elapsed)
        return replace(context, event_values=event.values, crit=self._crit_variable(event))


    def _crit_variable(self, event: RuleEvent) -> float:
        # 1 or 0 for a picked crit, else the expected value; an ability that isn't an attack doesn't crit.
        if not event.attack:
            return 0.0
        if event.crit is not None:
            return float(event.crit)
        return self._crit_chance(event)


    def _crit_chance(self, event: RuleEvent) -> float:
        return min(self.actors[event.owner].crit_source().get_stat(Stat.CRIT_P), 1)


    def _schedule_interval(self, bearer: Actor, instance: BuffInstance) -> None:
        next_tick = self._next_interval(instance)
        # A refresh can move the next tick; the event at the old tick no longer matches and is ignored.
        if next_tick is None:
            instance.next_interval = None  # e.g. a new stack made the end a decay: its end tick is gone
        elif next_tick != instance.next_interval:
            instance.next_interval = next_tick
            self.queue.setdefault(next_tick, []).append(BuffTick(bearer=bearer, buff=instance.definition.name, tick=next_tick))


    @staticmethod
    def _interval_seconds(instance: BuffInstance) -> float:
        context = replace(instance.source.formula_context(instance.slot), event_values=instance.values)
        return evaluate_formula(instance.definition.interval, context)


    @classmethod
    def _next_interval(cls, instance: BuffInstance) -> int | None:
        interval = cls._interval_seconds(instance)
        if interval <= 0:
            return None
        # The rhythm is set by the first stack, refreshes keep it. Without a duration it ticks until removed;
        # only the next tick is ever queued, and the simulation's end cap stops it.
        definition, last = instance.definition, instance.last_interval
        k = 0 if definition.tick_on_apply else 1
        while last is not None and instance.start + to_ticks(k * interval) <= last:
            k += 1
        rhythm_tick = instance.start + to_ticks(k * interval)
        if instance.end is None or rhythm_tick <= instance.end:
            return rhythm_tick
        # A decaying end isn't the last one, the rhythm goes on after it (rescheduled in _run_endings).
        ticks_at_end = definition.tick_on_end and not instance.decays and (last is None or instance.end > last)
        return instance.end if ticks_at_end else None


    def _interval_events(self, buff_tick: BuffTick) -> list[RuleEvent]:
        instance = self.actors[buff_tick.bearer].active_buffs.get(buff_tick.buff)
        if instance is None or instance.next_interval != buff_tick.tick:
            return []
        instance.last_interval = buff_tick.tick
        instance.next_interval = None
        self._schedule_interval(buff_tick.bearer, instance)
        owner = self._actor_of(instance.source)
        return [
            RuleEvent(rule=rule, slot=instance.slot, owner=owner, target=buff_tick.bearer, bearer=buff_tick.bearer,
                      buff=buff_tick.buff, cast=instance.cast, values=instance.values)
            for rule in instance.definition.rules if rule.trigger == Trigger.ON_INTERVAL
        ]


    def _attack(self, props: AttackProps, event: RuleEvent, tick: int) -> None:
        # Like a basic attack: it starts now, launches after its windup (on-attack) and flies with the attack missile.
        owner, context = self.actors[event.owner], self._context(event, event.target)
        cast = self._new_cast()
        self.attack_factors[cast] = evaluate_formula(props.on_hit_factor, context)
        attack_speed = evaluate_formula(props.attack_speed, context) if props.attack_speed else owner.get_stat(Stat.ATTACKSPEED_P)
        windup = owner.windup_time(1 / attack_speed)
        damage = DamageAction(type_=RuleActionType.DAMAGE, props=DamageProps(
            target=props.target, amount=props.amount, dmg_type=[DamageType.BASIC],
            dmg_sub_type=DamageSubType.PHYSIC, can_crit=props.can_crit))
        # A new attack: neither the triggering attack's crit choice nor its on-hit factor carries over.
        hit = replace(event, rule=owner.attack_rule([damage]), cast=cast, crit=None, attack=True, damage_factor=1,
                      blockable=self._is_blockable(event))
        self._queue_hit(hit, tick + to_ticks(windup))
        if not props.on_attack:
            return
        target = self._resolve_target(props.target, event)
        self._fire(Trigger.ON_ATTACK_START, event.owner, target, event.slot, tick, cast=cast,
                   damage_factor=self.attack_factors[cast])
        self._fire(Trigger.ON_ATTACK, event.owner, target, event.slot, tick + to_ticks(windup), cast=cast,
                   damage_factor=self.attack_factors[cast])


    def _crit_factor(self, event: RuleEvent, context: FormulaContext) -> float:
        # A base of 1.0 (Ashe) means crits deal no extra damage, even with bonus crit damage (practice tool, Infinity
        # Edge); her passive still reads that bonus. Without a choice the expected value is used.
        owner = self.actors[event.owner].crit_source()
        if event.crit_damage is not None:
            crit_damage = evaluate_formula(event.crit_damage, context)
        elif owner.get_base_stat(Stat.CRIT_DAMAGE) <= 1:
            return 1
        else:
            crit_damage = owner.get_stat(Stat.CRIT_DAMAGE)
        if event.crit is not None:
            return crit_damage if event.crit else 1
        return 1 + self._crit_chance(event) * (crit_damage - 1)


    @staticmethod
    def _life_steal(props: DamageProps, owner: Character) -> float:
        # Life steal heals from basic damage and on-hit damage, not from abilities or reactive damage (Thornmail).
        if {DamageType.BASIC, DamageType.ON_HIT} & set(props.dmg_type):
            return owner.get_stat(Stat.LIFE_STEAL_P)
        return 0


    @staticmethod
    def _dealt_factor(sub_type: DamageSubType, slot: ActionType, owner: Character) -> float:
        # Damage dealt modifiers add up (wiki "Damage modifier", since V26.09). Ignite and Smite ignore them.
        if slot in SUMMONER_SLOTS:
            return 1
        modifier = owner.get_stat(Stat.ALL_DAMAGE_DEALT_P)
        if sub_type != DamageSubType.TRUE:
            modifier += owner.get_stat(Stat.DAMAGE_DEALT_P)
        return max(1 + modifier, 0)


    def _damage(self, props: DamageProps, event: RuleEvent) -> QueueComponent:
        target, context = self._target_and_context(props.target, event)
        sub_type = self.actors[event.owner].resolve_damage_sub_type(props.dmg_sub_type)
        flat_pen, percent_pen = self.actors[event.owner].get_penetration(sub_type)
        value = evaluate_formula(props.amount, context) * (1 if props.ignores_on_hit_factor else event.damage_factor)
        if props.can_crit:
            value *= self._crit_factor(event, context)
        processed = ProcessedDamageProperties(
            value=value,
            flat_pen=flat_pen,
            percent_pen=percent_pen,
            dmg_sub_type=sub_type,
            vamp=props.vamp,
            life_steal=self._life_steal(props, self.actors[event.owner]),
            omnivamp=0 if event.slot in SUMMONER_SLOTS else self.actors[event.owner].get_stat(Stat.OMNIVAMP_P),
            dealt_factor=self._dealt_factor(sub_type, event.slot, self.actors[event.owner]),
            # A pet's damage is pet damage (wiki), whatever its own tags are.
            tags=list(props.dmg_type) + ([DamageType.PET] if not self.actors[event.owner].is_champion and DamageType.PET not in props.dmg_type else [])
        )
        return QueueComponent(source=event.slot, actor=event.owner, target=target, type_=EffectType.DAMAGE, props=processed,
                              origin=self._origin(event), cast=event.cast)


    def _heal(self, props: HealProps, event: RuleEvent) -> QueueComponent:
        target, context = self._target_and_context(props.target, event)
        processed = ProcessedHealProperties(value=evaluate_formula(props.amount, context))
        return QueueComponent(source=event.slot, actor=event.owner, target=target, type_=EffectType.HEAL, props=processed, origin=self._origin(event))


    def _shield(self, props: ShieldProps, event: RuleEvent) -> QueueComponent:
        target, context = self._target_and_context(props.target, event)
        processed = ProcessedShieldProperties(
            value=evaluate_formula(props.amount, context),
            duration=to_ticks(evaluate_formula(props.duration, context)),
            dmg_sub_type=props.dmg_sub_type,
            stack=props.stack,
            cap=evaluate_formula(props.max, context) if props.max is not None else math.inf
        )
        return QueueComponent(source=event.slot, actor=event.owner, target=target, type_=EffectType.SHIELD, props=processed, origin=self._origin(event))


    def _status(self, props: StatusProps, event: RuleEvent) -> QueueComponent:
        target, context = self._target_and_context(props.target, event)
        processed = ProcessedStatusProperties(
            type_=props.status,
            duration=to_ticks(evaluate_formula(props.duration, context)),
            strength=evaluate_formula(props.strength, context)
        )
        return QueueComponent(source=event.slot, actor=event.owner, target=target, type_=EffectType.STATUS, props=processed, origin=self._origin(event))


    def _resolve_target(self, target: Target, event: RuleEvent) -> Actor:
        match target:
            case Target.SELF:
                return event.owner
            case Target.TARGET:
                return event.target
            case Target.BEARER if event.bearer is not None:
                return event.bearer
            case Target.BEARER:
                raise DataError(f"Target '{target.value}' is only available inside buff rules")
            case Target.PET:
                pet = self._pet_of(event.owner)
                if pet is None:
                    raise DataError(f"{event.owner} has no pet")
                return pet
            case Target.OWNER:
                return self._owner_of(event.owner)
            case Target.ENEMY:
                return self._enemy_of(event.owner)


    def _origin(self, event: RuleEvent) -> Origin:
        # Rules without a trigger and outside a buff come from a cast (an item's active, not its passives).
        return self.actors[event.owner].origin(event.slot, event.buff, active=event.rule.trigger is None)


    def _misses_untargetable(self, action: RuleAction, event: RuleEvent, tick: int) -> bool:
        # Only debuffs already on the target keep ticking (bleed, Ignite); everything else is a new hit and misses:
        # attacks, abilities, delayed bursts and auras (a buff on their source).
        target = getattr(action.props, "target", None)
        if target is None:
            return False
        actor = self._resolve_target(target, event)
        if event.buff is not None and event.bearer == actor:
            return False
        return actor.team != event.owner.team and self.actors[actor].is_untargetable(tick)


    def _blocked_by_spell_shield(self, action: RuleAction, event: RuleEvent, tick: int, blocked: set[Actor]) -> bool:
        # Only what hits the enemy is blocked; the owner's own part (a refund, a self buff) still happens. An attack is
        # blocked when its hit lands, not when its windup starts (its hit event is `blockable`).
        target = getattr(action.props, "target", None)
        if target is None or isinstance(action, AttackAction):
            return False
        bearer = self._resolve_target(target, event)
        if bearer.team == event.owner.team or not self._is_blockable(event):
            return False
        # One shield blocks every instance of the cast that lands within 0.1 s (Kled Q), not other abilities or items
        # of the same cast instance (an on-cast item rule).
        window = (bearer, event.slot, event.cast)
        if bearer in blocked or (event.cast is not None and tick < self.spell_blocks.get(window, -math.inf)):
            return True
        shield = self.actors[bearer].spell_shield()
        if shield is None:
            return False
        blocked.add(bearer)
        if event.cast is not None:
            self.spell_blocks[window] = tick + to_ticks(SPELL_SHIELD_WINDOW)
        self._fire_spell_shield_block(bearer, shield, event, tick)
        self.actors[bearer].remove_buff(shield, tick)
        self._rescale_slowed_buffs(bearer, tick)
        return True


    def _cast_was_blocked(self, event: RuleEvent) -> bool:
        return event.cast is not None and (event.target, event.slot, event.cast) in self.spell_blocks


    def _is_blockable(self, event: RuleEvent) -> bool:
        return event.blockable or self.actors[event.owner].is_blocked_by_spell_shield(event.rule)


    def _fire_spell_shield_block(self, bearer: Actor, shield: str, event: RuleEvent, tick: int) -> None:
        # A spell shield's own rules react only to its own block (Banshee's Veil next to Sivir E), all others to any block.
        buffs = self.actors[bearer].active_buffs
        for triggered in self._triggered_events(Trigger.ON_SPELL_SHIELD_BLOCK, bearer, event.owner, event.slot, cast=event.cast):
            if triggered.buff in (None, shield) or not buffs[triggered.buff].definition.spell_shield:
                self._queue_rule(triggered, tick)


    def _rescale_slowed_buffs(self, bearer: Actor, tick: int) -> None:
        character = self.actors[bearer]
        for name, instance in list(character.active_buffs.items()):
            slowing = [entry.rate for entry in instance.definition.slowed_while if entry.buff in character.active_buffs]
            rate = min(slowing, default=1.0)
            if rate == instance.rate or instance.end is None:
                continue
            remaining = (instance.end - tick) * instance.rate
            instance.end = tick + math.ceil(round(remaining / rate, 6))
            instance.rate = rate
            self.queue.setdefault(instance.end, []).append(BuffEnd(bearer=bearer, buff=name, end=instance.end))
            self._schedule_interval(bearer, instance)  # a tick between the old and the new end comes or goes


    def _is_gone(self, actor: Actor) -> bool:
        character = self.actors[actor]
        return isinstance(character, PetCharacter) and character.expired


    def _buff_source(self, buff: str, owner: Actor) -> Character | None:
        # A pet's own buff runs as the pet (its stats, `owner_`, its rules), also when the owner applies it: Annie's
        # stun enrages Tibbers. Otherwise the first applier would decide, because a refresh keeps the source.
        pet_name = self.actors[owner].pet_buffs.get(buff)
        if pet_name is None:
            return self.actors[owner]
        pet = self._pet_of(owner, pet_name)
        return self.actors[pet] if pet else None


    def _pet_of(self, owner: Actor, name: str | None = None) -> Actor | None:
        pets = [
            actor for actor, character in self.actors.items()
            if isinstance(character, PetCharacter) and not character.expired and character.owner is self.actors[owner]
            and name in (None, character.name)
        ]
        if len(pets) > 1:
            raise NotImplementedError(f"{owner} has several pets, target 'pet' is ambiguous: {pets}")
        return pets[0] if pets else None


    def _owner_of(self, actor: Actor) -> Actor:
        return self._actor_of(self._pet(actor).owner)


    def _pet(self, actor: Actor) -> PetCharacter:
        pet = self.actors[actor]
        if not isinstance(pet, PetCharacter):
            raise DataError(f"{actor} is not a pet")
        return pet


    def _summon(self, name: str, owner: Actor, tick: int, cast: int | None = None) -> None:
        owner_character = self.actors[owner]
        definition, slot = owner_character.pet_definition(name)
        pet = PetCharacter(definition, owner_character, slot)
        pet.current_tick = pet.last_regen_tick = tick  # its regeneration starts with it, not with the fight
        pet_id = self._new_pet_id(owner, name)
        self.actors[pet_id] = pet
        owner_character.pets.append(pet)
        pet.end = tick + to_ticks(max(evaluate_formula(definition.duration, pet.formula_context(ActionType.PASSIVE)), 0))
        if not math.isinf(pet.end):
            self.queue.setdefault(pet.end, []).append(PetExpire(pet=pet_id))
        # The pet's start rules (Tibbers' aura) belong to the summoning cast.
        self._fire(Trigger.ON_START, pet_id, self._enemy_of(pet_id), ActionType.PASSIVE, tick, cast=cast)
        first_attack = evaluate_formula(definition.attack.first_attack_delay, pet.formula_context(ActionType.PASSIVE))
        self._queue_pet_attack(pet_id, tick + to_ticks(max(first_attack, 0)))

    def _reset_pet_attack(self, pet_id: Actor, tick: int) -> None:
        # Tibbers' enrage: he attacks at once instead of after his running timer (practice tool). Without a running timer
        # there is nothing to reset: the summon's enrage keeps his first attack delay, an attack started on this tick
        # its timer.
        pet = self._pet(pet_id)
        if pet.attack_start in (None, tick):
            return
        pet.reset_attack(tick)
        self._queue_pet_attack(pet_id, tick)

    def _queue_pet_attack(self, pet_id: Actor, tick: int) -> None:
        # Only the newest due counts, so an attack reset doesn't leave the old timer's attack behind.
        self._pet(pet_id).attack_due = tick
        self.queue.setdefault(tick, []).append(PetAttackDue(pet=pet_id))


    def _new_pet_id(self, owner: Actor, name: str) -> Actor:
        pet_id = f"{owner}.{name}"
        number = 2
        while pet_id in self.actors:
            pet_id = f"{owner}.{name}#{number}"
            number += 1
        return Actor(pet_id)


    def _pet_attack(self, pet_id: Actor, tick: int) -> None:
        pet = self._pet(pet_id)
        if pet.expired or tick >= pet.end or tick != pet.attack_due:
            return
        ready = pet.check_action_delay(ActionType.BA, tick)
        if ready > tick:
            self._queue_pet_attack(pet_id, ready)
            return
        target = self._enemy_of(pet_id)
        cast = self._new_cast()
        self._fire(Trigger.ON_ATTACK_START, pet_id, target, ActionType.BA, tick, cast=cast)
        action_effect = pet.do_action(Action(actor=pet_id, target=target, action_type=ActionType.BA), tick)
        for rule_event in action_effect.rule_events:
            rule_event.cast = cast
            self._queue_hit(rule_event, action_effect.tick)
        self._fire(Trigger.ON_ATTACK, pet_id, target, ActionType.BA, action_effect.tick, cast=cast)
        self._queue_pet_attack(pet_id, pet.cooldowns[ActionType.BA])


    def _expire_pet(self, pet_id: Actor, tick: int) -> None:
        # The pet's buffs end with it, also the ones it put on others (an aura on the enemy).
        pet = self._pet(pet_id)
        pet.expired = True
        for character in self.actors.values():
            for name, instance in list(character.active_buffs.items()):
                if character is pet or instance.source is pet:
                    character.remove_buff(name, tick)


    def _process_queue(self) -> None:
        while self.queue and min(self.queue) <= self.tick:
            self._process_tick(min(self.queue))


    def _process_remaining_queue(self) -> None:
        end = self.last_action_tick + to_ticks(MAX_SECONDS_AFTER_LAST_ACTION)
        while self.queue:
            q_tick = min(self.queue)
            if q_tick > end:
                self.queue.clear()
                break
            self.tick = max(self.tick, q_tick)
            self._process_tick(q_tick)


    def _process_tick(self, q_tick: int) -> None:
        try:
            self._run_tick(q_tick)
        except Exception as error:
            raise located(error, phase="effect", tick=q_tick)


    def _run_tick(self, q_tick: int) -> None:
        self._set_clock(q_tick)
        # Rules can queue more rules into this tick (damage triggers, on_stack); all of them still see what ends on it.
        while q_tick in self.queue:
            endings = []
            while q_tick in self.queue:
                entries = self.queue.pop(q_tick)
                endings += [entry for entry in entries if isinstance(entry, (BuffEnd, PetExpire))]
                self._run_entries(entries, q_tick)
            self._run_endings(endings, q_tick)
        self._record_buffs(q_tick)
        self._record_stats(q_tick)


    def _run_entries(self, entries: list[QueueEntry], q_tick: int) -> None:
        processed = []
        interval_events = self._now_or_queued(
            [event for entry in entries if isinstance(entry, BuffTick) for event in self._interval_events(entry)], q_tick)
        arrival_events = [event for entry in entries if isinstance(entry, DashEnd) for event in self._arrival_events(entry, q_tick)]
        arrival_events += [event for entry in entries if isinstance(entry, ChannelEnd)
                           for event in self._channel_end_events(entry, q_tick)]
        hits = [event for entry in entries if isinstance(entry, AttackLaunch) for event in self._launch(entry, q_tick)]
        rule_events = [entry for entry in entries if isinstance(entry, RuleEvent)] + interval_events + arrival_events + hits
        self._count_rule_events(rule_events, q_tick)
        for event in rule_events:
            try:
                components = self._run_rule(event, q_tick)
                processed.extend(components)
                processed.extend(self._on_hit_components(event, components, q_tick))
            except Exception as error:
                raise self._located_in_rule(error, event, q_tick)
        if processed:
            self._apply_components(processed, q_tick)
        # Like interval rules, an attack that starts on a buff's end tick still gets the buff (Tibbers' 5th enraged attack).
        for due in [entry for entry in entries if isinstance(entry, PetAttackDue)]:
            self._pet_attack(due.pet, q_tick)


    def _run_endings(self, endings: list[BuffEnd | PetExpire], q_tick: int) -> None:
        for expire in [entry for entry in endings if isinstance(entry, PetExpire)]:
            self._expire_pet(expire.pet, q_tick)
        for end in [entry for entry in endings if isinstance(entry, BuffEnd)]:
            bearer = self.actors[end.bearer]
            next_end = bearer.expire_buff(end.buff, end.end)
            if next_end is not None:
                self.queue.setdefault(next_end, []).append(BuffEnd(bearer=end.bearer, buff=end.buff, end=next_end))
            self._rescale_slowed_buffs(end.bearer, q_tick)
            if end.buff in bearer.active_buffs:
                # The interval gave up at the old end; the stacks left keep ticking in the same rhythm, also without an end.
                self._schedule_interval(end.bearer, bearer.active_buffs[end.buff])


    def _arrival_events(self, dash: DashEnd, q_tick: int) -> list[RuleEvent]:
        """The stage's arrival rules without delay run in this tick; delayed ones and other rules reacting to the dash are queued."""
        if self.dashes.get(dash.owner) is dash:
            del self.dashes[dash.owner]
        self._fire(Trigger.ON_DASH_END, dash.owner, dash.target, dash.slot, q_tick, cast=dash.cast)
        return self._now_or_queued(dash.rule_events, q_tick)


    def _channel_end_events(self, channel: ChannelEnd, q_tick: int) -> list[RuleEvent]:
        """The stage's `on_channel_end` rules without delay run in this tick, the others are queued; other rules reacting to
        the end are queued. At a release `channeled` is shorter."""
        if self.channels.get(channel.owner) is channel:
            del self.channels[channel.owner]
        channeled = {"channeled": min(channel.duration, (channel.end - channel.start) * TICK_SECONDS)}
        self._fire(Trigger.ON_CHANNEL_END, channel.owner, channel.target, channel.slot, q_tick, values=channeled,
                   cast=channel.cast)
        return self._now_or_queued([replace(event, values=event.values | channeled) for event in channel.rule_events], q_tick)


    def _check_interrupts(self, tick: int) -> None:
        """A CC that landed in this tick cancels a windup, breaks a channel or stops a dash (the breakers above)."""
        for actor in (Actor.BLUE, Actor.RED):
            character = self.actors[actor]
            windup = self.windups.get(actor)
            if windup and windup.start <= tick < windup.launch and character.status_applied(
                    UNCANCELLABLE_WINDUP_BREAKERS if windup.uncancellable else WINDUP_BREAKERS, tick):
                self._cancel_windup(actor, windup, tick)
            channel = self.channels.get(actor)
            if channel and channel.start <= tick < channel.end and character.status_applied(CHANNEL_BREAKERS, tick):
                self._break_channel(channel, tick)
            dash = self.dashes.get(actor)
            if dash and dash.start <= tick < dash.end and character.status_applied(DASH_BREAKERS, tick):
                self._stop_dash(dash, tick)


    def _cancel_windup(self, actor: Actor, windup: Windup, tick: int) -> None:
        # The attack never launches: no hit and no on-attack rules; what reacted to its start stays.
        del self.windups[actor]
        self._drop_from_queue(lambda entry: isinstance(entry, AttackLaunch) and entry.hit.cast == windup.cast
                              or isinstance(entry, RuleEvent) and entry.cast == windup.cast
                              and entry.rule.trigger == Trigger.ON_ATTACK)
        self.actors[actor].cancel_windup(windup.launch, tick)
        self._interrupted(windup.cast, end=tick)
        if windup.restart:
            self.restarts[actor] = windup.restart
            self.lane_ticks[actor] = tick
            self.lane_changes.add(actor)


    def _break_channel(self, channel: ChannelEnd, tick: int) -> None:
        # A break cancels everything the cast still has queued; a release lands the stage's rules now instead.
        del self.channels[channel.owner]
        if channel.release:
            self._drop_from_queue(lambda entry: entry is channel)
        else:
            self._drop_from_queue(lambda entry: self._cast_of(entry) == channel.cast)
        self.actors[channel.owner].end_channel_early(channel, tick)
        self._interrupted(channel.cast, channel_end=tick)
        if self.lane_channels.get(channel.owner) is channel:
            self.lane_channels[channel.owner] = replace(channel, end=tick)
            self.lane_changes.add(channel.owner)
        channeled = {"channeled": (tick - channel.start) * TICK_SECONDS}
        for event in channel.interrupt_events:
            self._queue_rule(replace(event, values=event.values | channeled), tick)
        self._fire(Trigger.ON_CHANNEL_INTERRUPT, channel.owner, channel.target, channel.slot, tick, values=channeled,
                   cast=channel.cast)
        if channel.release:
            self.queue.setdefault(tick, []).append(replace(channel, end=tick))


    def _stop_dash(self, dash: DashEnd, tick: int) -> None:
        # The owner lands where it is: no arrival rules.
        del self.dashes[dash.owner]
        self._drop_from_queue(lambda entry: entry is dash)
        self.actors[dash.owner].cut_lock(dash.end, tick)
        self._interrupted(dash.cast, dash_end=tick)


    def _interrupted(self, cast: int | None, **cut: int) -> None:
        # Pet attacks and casts outside the combo have no timing.
        timing = self.action_timings.get(cast)
        if timing:
            for field_name, tick in cut.items():
                setattr(timing, field_name, tick)
            timing.interrupted = True


    def _drop_from_queue(self, dropped: Callable[[QueueEntry], bool]) -> None:
        for q_tick in list(self.queue):
            kept = [entry for entry in self.queue[q_tick] if not dropped(entry)]
            if kept:
                self.queue[q_tick] = kept
            else:
                del self.queue[q_tick]


    @staticmethod
    def _cast_of(entry: QueueEntry) -> int | None:
        if isinstance(entry, AttackLaunch):
            return entry.hit.cast
        return getattr(entry, "cast", None)


    def _located_in_rule(self, error: Exception, event: RuleEvent, q_tick: int) -> Exception:
        owner = self.actors[event.owner]
        return located(error, phase="effect", tick=q_tick, origin=self._origin(event), champion=owner.name,
                       rule=owner.rule_position(event.rule))


    def _count_rule_events(self, events: list[RuleEvent], q_tick: int) -> None:
        tick, count = self.rule_events_in_tick
        count = len(events) + (count if tick == q_tick else 0)
        self.rule_events_in_tick = (q_tick, count)
        if count > MAX_RULE_EVENTS_PER_TICK:
            origins = sorted({describe(self._origin(event)) for event in events})
            raise DataError(f"rules keep triggering each other without a delay: {'; '.join(origins)}")


    def _apply_components(self, processed: list[QueueComponent], q_tick: int) -> None:
        evaluated_entries = processed
        effect_results = []
        while evaluated_entries:
            # Damage can cause follow-up effects in the same tick (vamp heals), so repeat until nothing is left.
            follow_ups = []
            for actor, character in self.actors.items():
                new_entries, results = character.take_effects([entry for entry in evaluated_entries if entry.target == actor], q_tick)
                follow_ups += new_entries
                effect_results += results
            evaluated_entries = follow_ups

        self.effect_list.append(TickEvent(
            tick=q_tick,
            result=effect_results
        ))
        self._record_deaths(q_tick)
        self._check_interrupts(q_tick)
        self._fire_damage_triggers(effect_results, q_tick)


    def _record_deaths(self, tick: int) -> None:
        # The simulation goes on after a death, so the chart can show the overkill.
        for actor, character in self.actors.items():
            if character.current_hp <= 0 and actor not in self.deaths:
                self.deaths[actor] = tick
