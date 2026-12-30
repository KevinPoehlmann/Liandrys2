from collections import defaultdict
from dataclasses import dataclass, replace
from typing import Iterable, Iterator, NamedTuple
import math

from src.server.models.ability import Ability, ChampionAbility
from src.server.models.enums import (
    ActionType,
    AdaptiveType,
    BUFF_UPDATE_TICKS,
    Actor,
    CASTING_RESOURCES,
    CooldownStage,
    RecastFrom,
    CostResource,
    DamageSubType,
    EffectType,
    OriginKind,
    RangeType,
    RuleActionType,
    Stat,
    stat_growth,
    StatMode,
    StatusType,
    Target,
    Trigger,
    TICK_SECONDS,
    to_ticks,
    UnitKind
)
from src.server.models.champion import Champion
from src.server.models.item import Item
from src.server.models.missile import Missile
from src.server.models.passive import Passive
from src.server.models.rune import Rune
from src.server.models.pet import Pet
from src.server.models.request import Rank, Action
from src.server.models.result import BaseStats, EffectResult, MainStats, Origin, ScenarioInput, StatSnapshot
from src.server.models.rule import (
    AttackDamage, Buff as BuffDefinition, DamageAction, DamageProps, Input, is_choice, PayCostAction, PayCostProps, Rule, Stage, StatModifier
)
from src.server.models.summonerspell import Summonerspell
from src.server.simulation.buff_instance import BuffInstance
from src.server.simulation.components import (
    ProcessedCostProperties,
    ProcessedDamageProperties,
    ProcessedHealProperties,
    ProcessedShieldProperties,
    ProcessedStatusProperties,
    QueueComponent
)
from src.server.simulation.events import ActionEffect, ChannelEnd, DashEnd, RuleEvent
from src.server.simulation.exceptions import ComboError, DataError, NotEnteredError, located
from src.server.simulation.formula import FormulaContext, evaluate_formula
from src.server.simulation.setup_hooks import run_setup_hooks

MULTIPLICATIVE_STATS = {Stat.ARMOR_PEN_P, Stat.MAGIC_PEN_P, Stat.TENACITY_P}
# Damage amplifications from several sources multiply (Hemoplague notes).
COMPOUNDING_STATS = {Stat.DAMAGE_TAKEN_P}

# Health, mana and energy regenerate every 0.5 s (16 engine loops), half of the per-second stat each time.
ATTACKSPEED_CAP = 3.003
ATTACKSPEED_FLOOR = 0.2
REGEN_SECONDS = 0.5
REGEN_TICKS = to_ticks(REGEN_SECONDS)
SUMMONER_SLOTS = (ActionType.S1, ActionType.S2)
RUNE_SLOTS = tuple(ActionType(f"rune{n}") for n in range(1, 10))
EXTRA_SLOTS = tuple(ActionType(f"x{n}") for n in range(1, 10))
CHAMPION_SLOTS = {ActionType.PASSIVE, ActionType.Q, ActionType.W, ActionType.E, ActionType.R, *EXTRA_SLOTS}
ADAPTIVE_AD_RATIO = 0.6  # one adaptive force is 0.6 bonus AD or 1 AP
# Stage rules with these triggers don't land when the cast time ends, but when the stage's dash or channel ends or breaks.
STAGE_END_TRIGGERS = {Trigger.ON_DASH_END, Trigger.ON_CHANNEL_END, Trigger.ON_CHANNEL_INTERRUPT}
INVENTORY_SLOTS = (ActionType.I1, ActionType.I2, ActionType.I3, ActionType.I4, ActionType.I5, ActionType.I6, ActionType.I7)
ITEM_SLOTS = (*INVENTORY_SLOTS, ActionType.ROLE_QUEST)


class Lock(NamedTuple):
    until: int
    exceptions: set[ActionType]  # slots that may start anyway
    casting: ActionType | None = None  # the slot whose cast time or windup this is; `Stage.usable_during_casts` ignores those


class Recast(NamedTuple):
    """A pending recast: the stage it casts next and the ticks of the casts its window can count from."""
    stage: int
    previous_cast: int
    first_cast: int


@dataclass
class StatusRecord:
    """A status that landed on this unit, for the timeline; a cleanse cuts its end."""
    type_: StatusType
    start: int
    end: int | None
    strength: float
    source: Actor
    origin: Origin | None


class ShieldInstance(NamedTuple):
    expires: int
    value: float
    source: ActionType
    actor: Actor
    origin: Origin | None


SLOT_COOLDOWN_REDUCTION = {
    ActionType.Q: Stat.Q_COOLDOWN_REDUCTION,
    ActionType.W: Stat.W_COOLDOWN_REDUCTION,
    ActionType.E: Stat.E_COOLDOWN_REDUCTION,
    ActionType.R: Stat.R_COOLDOWN_REDUCTION,
}


def soft_cap_movespeed(speed: float) -> float:
    # League's movement speed soft caps (see docs/league-mechanics.md).
    if speed > 490:
        return speed * 0.5 + 230
    if speed > 415:
        return speed * 0.8 + 83
    if speed >= 220:
        return speed
    if speed >= 0:
        return 110 + speed * 0.5
    return 110 + speed * 0.01


def clamp_attackspeed(attack_speed: float) -> float:
    # Every unit's attack speed lies between 0.2 and 3.003 (wiki, Attack speed#Cap and floor).
    return min(max(attack_speed, ATTACKSPEED_FLOOR), ATTACKSPEED_CAP)


class Character():
    kind: UnitKind = UnitKind.CHAMPION
    require_validated: bool = True
    min_health: float = -math.inf  # the simulation goes on after a death to show the overkill
    # False (the setup panel): unknown inputs and values of the wrong shape are left out, the bounds go unchecked.
    strict_scenario: bool = True
    ad_to_ap_slots: frozenset[ActionType] = frozenset()  # slots whose AD ratios read AP (Hijack)
    def __init__(self, champion: Champion, lvl: int, rank: Rank, items: list[Item | None], scenario: dict[str, float] | None = None,
                 summonerspells: list[Summonerspell | None] | None = None, runes: list[Rune] | None = None,
                 require_validated: bool = True, opponent: Champion | None = None, strict_scenario: bool = True,
                 role_quest: Item | None = None) -> None:
        setup = run_setup_hooks(champion, opponent)
        self.strict_scenario = strict_scenario
        champion = setup.champion
        self.champion: Champion = champion
        self.require_validated = require_validated  # False: the data checks cast drafts, before a human validates them
        self.name: str = champion.name
        self.passive: Passive = champion.passive
        self.points: Rank = rank
        abilities = {ActionType.Q: champion.q, ActionType.W: champion.w, ActionType.E: champion.e, ActionType.R: champion.r}
        ability_dict = {slot: (ability, self._learned_rank(ability, slot)) for slot, ability in abilities.items()}
        extras = dict(zip(EXTRA_SLOTS, champion.extra_abilities))
        ability_dict |= {slot: (ability, self._learned_rank(ability, ability.rank_from)) for slot, ability in extras.items()}
        self.extra_slots: dict[str, ActionType] = {ability.key: slot for slot, ability in extras.items()}
        self.ad_to_ap_slots = frozenset(self.extra_slots[key] for key in setup.ad_to_ap)
        # Summoner spells run like abilities in the slots S1 and S2, always at rank 1.
        spells = {slot: spell for slot, spell in zip(SUMMONER_SLOTS, summonerspells or []) if spell}
        ability_dict |= {slot: (spell.ability, 1) for slot, spell in spells.items()}
        self.summoner_names: dict[ActionType, str] = {slot: spell.name for slot, spell in spells.items()}
        # A list position is its slot, so an empty slot (None) keeps the later items in theirs.
        item_slots = {slot: item for slot, item in zip(INVENTORY_SLOTS, items) if item}
        item_slots |= {ActionType.ROLE_QUEST: role_quest} if role_quest else {}
        self._setup(lvl, item_slots, ability_dict, scenario or {}, runes or [])


    def _setup(self, level: int, item_slots: dict[ActionType, Item], ability_dict: dict[ActionType, tuple[Ability, int]], scenario: dict[str, float],
               runes: list[Rune] = ()) -> None:
        self.current_tick: int = 0
        # To the enemy, set by the simulation: edge to edge, center to center, and a missile's flight (center to hitbox).
        self.distance: float = 0
        self.center_distance: float = 0
        self.flight_distance: float = 0
        self.level: int = level
        self.items: list[Item] = list(item_slots.values())
        self.shields: list[ShieldInstance] = []
        self.status_effects: dict[StatusType, list[tuple[int, float]]] = defaultdict(list)
        self.status_applied_ticks: dict[StatusType, int] = {}  # the tick each status last landed
        self.status_log: list[StatusRecord] = []
        self.stat_log: list[StatSnapshot] = []
        self.recording_stats: bool = True

        self.evaluating_stat: set = set()
        self.ignoring_conversions: bool = False

        self.item_slots: dict[ActionType, Item] = item_slots
        # Item actives run like abilities in their item's slot, always at rank 1 (like summoner spells).
        actives = {slot: (item.active, 1) for slot, item in self.item_slots.items() if item.active}
        self.ability_dict: dict[ActionType, tuple[Ability, int]] = ability_dict | actives
        self.rune_slots: dict[ActionType, Rune] = dict(zip(RUNE_SLOTS, runes))
        self.equipment_passives: list[tuple[Passive, ActionType]] = self._item_passives() + [
            (rune.passive, slot) for slot, rune in self.rune_slots.items()]
        self.running_containers: list[tuple[Ability | Passive, ActionType]] = [
            (container, slot) for container, slot in self._uncast_containers() if self._runs(container)]
        self.slot_values: dict[ActionType, dict[str, str]] = self._collect_named_values()
        self.choosing_adaptive: bool = False
        self.pet_definitions: dict[str, tuple[Pet, ActionType]] = {
            pet.name: (pet, slot) for slot, (ability, _) in self.ability_dict.items() for pet in ability.pets
        }
        self.pet_buffs: dict[str, str] = {
            buff.name: pet.name for pet, _ in self.pet_definitions.values() for buff in pet.passive.buffs
        }
        self.scenario: dict[str, float] = self._scenario(scenario)
        self.cooldowns: dict[ActionType, int] = {
            ActionType.BA: 0,
            ActionType.Q: 0,
            ActionType.W: 0,
            ActionType.E: 0,
            ActionType.R: 0,
        } | {slot: 0 for slot in self.ability_dict} | {slot: 0 for slot in self.item_slots}
        self.attack_start: int | None = None
        self.buff_definitions: dict[str, tuple[BuffDefinition, ActionType]] = self._collect_buff_definitions()
        self.blockable_rules: set[int] = self._collect_blockable_rules()
        self.extra_homes: dict[ActionType, ActionType] = self._extra_homes()
        self.single_use_slots: dict[ActionType, str] = self._single_use_slots()
        self.active_buffs: dict[str, BuffInstance] = {}
        self.pets: list[Character] = []  # every pet it summoned, also expired ones
        self.pending_cooldowns: dict[str, ActionType] = {}  # buff -> slot whose cooldown starts when the buff ends
        self.locks: list[Lock] = []
        self.recasts: dict[ActionType, Recast] = {}  # while a recast is possible
        self.single_use_ends: dict[str, int | None] = {}  # a single-use buff's own end, while a recast window cuts it short
        self.max_hp: float = self.get_stat(Stat.HP)  # the maximum `current_hp` last followed (follow_max_hp)
        self.converted_hp: float = self._converted_hp()  # the part of it from conversions
        self.current_hp: float = self.max_hp
        self.hp_at_tick_start: tuple[int, float] = (-1, self.current_hp)  # (tick, health before its first effect)
        self.resource: CostResource = self._casting_resource()
        self.current_resource: float = self._max_resource()
        self.last_regen_tick: int = 0
        self.damage_taken: float = 0
        self.healed: float = 0
        self.damage_shielded: float = 0
        self._check_scenario(scenario)


    @property
    def is_ranged(self) -> bool:
        overrides = [instance.definition.range_type for instance in self.active_buffs.values() if instance.definition.range_type]
        return (overrides[-1] if overrides else self.champion.range_type) == RangeType.RANGED

    @property
    def is_champion(self) -> bool:
        return self.kind == UnitKind.CHAMPION

    @property
    def gameplay_radius(self) -> float:
        return self.champion.gameplay_radius

    def missile(self, name: str) -> Missile:
        if name not in self.champion.missiles:
            raise DataError(f"{self.champion.name} has no missile '{name}' in this patch")
        return self.champion.missiles[name]

    def attack_missile_speed(self) -> float:
        # Melee attacks hit at the end of the windup; the cougar form makes Nidalee melee.
        return self.champion.missile_speed if self.is_ranged else 0

    def attack_rule(self, actions: list, delay: str = "0") -> Rule:
        """The rule that carries an attack's hit: a buff's missile (Fishbones' rockets), else the attack's speed."""
        overrides = [instance.definition.attack_missile for instance in self.active_buffs.values()
                     if instance.definition.attack_missile]
        if overrides and self.is_ranged:
            return Rule(actions=actions, delay=delay, missile=overrides[-1])
        return Rule(actions=actions, delay=delay, speed=str(self.attack_missile_speed()))

    def resolve_slot(self, slot: ActionType) -> ActionType:
        """The slot a key press uses now: an own buff can put an extra ability on it (Q is Takedown in cougar form)."""
        for instance in self.active_buffs.values():
            if instance.source is self and slot in instance.definition.replaces:
                return self.extra_slots[instance.definition.replaces[slot]]
        return slot

    def modify_cooldown(self, slot: ActionType, tick: int, amount: float, reset: bool, at_most: float | None) -> None:
        if slot not in self.cooldowns:
            if slot in SUMMONER_SLOTS or slot in ITEM_SLOTS:
                return  # an empty slot of the build has no cooldown to change
            raise DataError(f"{slot.value.upper()} has no cooldown to modify; give the rule a slot")
        ready = self.cooldowns[slot]
        if reset:
            ready = tick
        ready = max(tick, ready - to_ticks(amount)) if amount else ready
        if at_most is not None:
            ready = min(ready, tick + to_ticks(at_most))
        self.cooldowns[slot] = ready
        if slot == ActionType.BA:
            self.attack_start = None

    def counts_as_cast(self, slot: ActionType, tick: int) -> bool:
        if slot not in self.ability_dict:
            return True
        stage = self.stage_at(slot, tick)
        if stage is None or stage.counts_as_cast is None:
            return self.ability_dict[slot][0].counts_as_cast
        return stage.counts_as_cast

    def _item_passives(self) -> list[tuple[Passive, ActionType]]:
        # A unique passive is a shared named effect (Spellblade): several items give it only once.
        passives, unique_names = [], set()
        for slot, item in self.item_slots.items():
            for passive in item.passives:
                if passive.unique:
                    if passive.name in unique_names:
                        continue
                    unique_names.add(passive.name)
                passives.append((passive, slot))
        return passives

    def _uncast_containers(self) -> list[tuple[Ability | Passive, ActionType]]:
        """The containers whose own rules and stats act without a cast: passives, and abilities with points in them."""
        abilities = [(ability, slot) for slot, (ability, rank) in self.ability_dict.items() if rank > 0]
        return [(self.passive, ActionType.PASSIVE)] + abilities + self.equipment_passives

    def _runs(self, container: Ability | Passive) -> bool:
        # Without drafts an unvalidated container stays out; its buffs stay defined, validated parts may apply them.
        return container.validated or not self.require_validated

    def _acting_containers(self) -> Iterator[tuple[Ability | Passive, ActionType]]:
        for container, slot in self.running_containers:
            if slot not in self.single_use_slots or self._is_held_or_active(slot):
                yield container, slot

    def _is_held_or_active(self, slot: ActionType) -> bool:
        """A stolen ult's passive part counts while Sylas holds it and while it is active (wiki; Annie's penetration
        measured): one of its buffs runs on him or its pet lives."""
        return (self.single_use_slots[slot] in self.active_buffs
                or any(buff.slot == slot and buff.source is self for buff in self.active_buffs.values())
                or any(pet.summon_slot == slot and not pet.expired for pet in self.pets))

    def unvalidated_parts(self) -> list[Origin]:
        """What acts without a cast but isn't validated (left out, or run as a draft). An unvalidated ability without
        own rules or stats needs no warning: casting it fails."""
        origins = [self.origin(slot, buff=container.name if slot in self.item_slots else None)
                   for container, slot in self._uncast_containers()
                   if not container.validated and (isinstance(container, Passive) or container.rules or container.stats)]
        return list(dict.fromkeys(origins))

    def _containers(self) -> list[tuple[Ability | Passive, ActionType]]:
        containers = [(self.passive, ActionType.PASSIVE)]
        containers += [(ability, slot) for slot, (ability, _) in self.ability_dict.items()]
        containers += self.equipment_passives
        # The owner can apply its pets' buffs too, e.g. Annie's stun enrages Tibbers.
        return containers + [(pet.passive, slot) for pet, slot in self.pet_definitions.values()]

    def _collect_buff_definitions(self) -> dict[str, tuple[BuffDefinition, ActionType]]:
        definitions, items = {}, {}
        for container, slot in self._containers():
            item = self.item_slots[slot].item_id if slot in self.item_slots else None
            for buff in container.buffs:
                if buff.name in definitions:
                    # Two copies of one item (two Recurve Bows) share its buffs; each copy's rules still run.
                    if item and items.get(buff.name) == item:
                        continue
                    raise DataError(f"Buff '{buff.name}' is defined twice for {self.name}")
                definitions[buff.name], items[buff.name] = (buff, slot), item
        return definitions


    def _single_use_slots(self) -> dict[ActionType, str]:
        """The extra abilities a single-use buff puts on a key (Hijack's stolen ult) -> that buff."""
        return {self.extra_slots[key]: name for name, (definition, _) in self.buff_definitions.items()
                if definition.single_use for key in definition.replaces.values()}

    def _extra_homes(self) -> dict[ActionType, ActionType]:
        """The key an extra ability sits on (Takedown on Q), for its origin."""
        homes = {}
        for name, (definition, _) in self.buff_definitions.items():
            for slot, key in definition.replaces.items():
                if key not in self.extra_slots:
                    raise DataError(f"Buff '{name}' puts the extra ability '{key}' on {slot.value.upper()}, "
                                    f"but {self.name} has none with that key")
                homes[self.extra_slots[key]] = slot
        return homes

    def _scenario(self, given: dict[str, float]) -> dict[str, float]:
        inputs = {declared.name: declared for declared, _ in self._declared_inputs()}
        if not self.strict_scenario:
            given = {name: value for name, value in given.items()
                     if name in inputs and inputs[name].many == isinstance(value, list)}
        unknown = set(given) - set(inputs)
        if unknown:
            raise ComboError(f"Unknown scenario inputs for {self.name}: {sorted(unknown)}")
        # The shape before the setup, whose stat formulas would fail on it; the bounds after (_check_scenario).
        for name, value in given.items():
            self._check_shape(inputs[name], value)
        return {name: given.get(name, declared.default) for name, declared in inputs.items()}

    def _check_scenario(self, given: dict[str, float]) -> None:
        # After the setup, because a bound is a formula that may read stats and named values.
        if not self.strict_scenario:
            return
        for declared, slot in self._declared_inputs():
            if declared.name in given:
                self._check_input(declared, given[declared.name], slot)

    @staticmethod
    def _check_shape(declared: Input, value: float | list[float]) -> None:
        if declared.many != isinstance(value, list):
            raise ComboError(f"Input '{declared.name}' takes {'a list of values' if declared.many else 'one value'}, got {value}")

    def _check_input(self, declared: Input, value: float | list[float], slot: ActionType) -> None:
        self._check_shape(declared, value)
        values = value if isinstance(value, list) else [value]
        if declared.choices:
            for single in values:
                if not is_choice(single, declared.choices):
                    raise ComboError(f"Input '{declared.name}' takes the index of one of {declared.choices} "
                                     f"(0 to {len(declared.choices) - 1}), got {single}")
            return
        low, high = self._input_bound(declared.min, slot, -math.inf), self._input_bound(declared.max, slot, math.inf)
        for single in values:
            if not low <= single <= high:
                raise ComboError(f"Input '{declared.name}' must be between {low:g} and {high:g}, got {single}")

    def _input_bound(self, bound: str | None, slot: ActionType, unbounded: float) -> float:
        return unbounded if bound is None else evaluate_formula(bound, self.formula_context(slot))

    def _cast_params(self, ability: Ability, action: Action) -> dict[str, float]:
        declared = {i.name: i for i in ability.inputs if i.per_cast}
        unknown = set(action.params) - set(declared)
        if unknown:
            raise ComboError(f"Unknown parameters for {action.action_type}: {sorted(unknown)}, it takes {sorted(declared)}")
        for name, value in action.params.items():
            self._check_input(declared[name], value, action.action_type)
        return dict(action.params)

    def scenario_inputs(self) -> list[ScenarioInput]:
        return [ScenarioInput(name=declared.name, slot=slot, origin=self.origin(slot), description=declared.description,
                              default=declared.default, min=self._shown_bound(declared.min, slot),
                              max=self._shown_bound(declared.max, slot), per_cast=declared.per_cast, many=declared.many,
                              choices=declared.choices)
                for declared, slot in self._declared_inputs()]

    def _shown_bound(self, bound: str | None, slot: ActionType) -> float | None:
        value = self._input_bound(bound, slot, math.inf)
        return None if math.isinf(value) else value

    def _declared_inputs(self) -> list[tuple[Input, ActionType]]:
        return [(declared, slot) for container, slot in self._containers() for declared in container.inputs]

    def _collect_blockable_rules(self) -> set[int]:
        """The ids of the rules a spell shield blocks: the container's flag, unless the rule sets its own.
        DoT ticks never are, the wiki's "persistent damage" (Malzahar E keeps ticking)."""
        blockable = set()
        for container, _ in self._containers():
            stage_rules = [rule for stage in getattr(container, "stages", []) for rule in stage.rules]
            buff_rules = [rule for buff in container.buffs for rule in buff.rules]
            for rule in container.rules + stage_rules + buff_rules:
                default = container.blocked_by_spell_shield and rule.trigger != Trigger.ON_INTERVAL
                if rule.blocked_by_spell_shield if rule.blocked_by_spell_shield is not None else default:
                    blockable.add(id(rule))
        return blockable

    def is_blocked_by_spell_shield(self, rule: Rule) -> bool:
        return id(rule) in self.blockable_rules

    def spell_shield(self) -> str | None:
        """The name of an active spell shield buff; with several, the one that ends first breaks."""
        shields = [(instance.end if instance.end is not None else math.inf, name)
                   for name, instance in self.active_buffs.items() if instance.definition.spell_shield]
        return min(shields)[1] if shields else None


    def _learned_rank(self, ability: ChampionAbility, points_slot: ActionType) -> int:
        return 1 if ability.unranked else self.get_points(points_slot)

    def get_points(self, slot: ActionType) -> int:
        """The ability points in Q/W/E/R (`rank_q`); differs from the rank only for an `unranked` ability."""
        return getattr(self.points, slot.value, 0)

    def get_rank(self, slot: ActionType) -> int:
        return self.ability_dict[slot][1] if slot in self.ability_dict else 0

    def get_buff_stacks(self, buff: str) -> int:
        instance = self.active_buffs.get(buff)
        return instance.stacks if instance else 0

    def get_buff_elapsed(self, buff: str) -> float:
        """Share of the buff's duration that has run out, 0 to 1; a slowed duration runs out slower."""
        instance = self.active_buffs.get(buff)
        if instance is None or instance.end is None or instance.duration == 0:
            return 0.0
        return min(max(self._buff_clock(instance) / instance.duration, 0.0), 1.0)

    def get_buff_remaining(self, buff: str) -> float:
        """Seconds until the buff is gone (with `stack_decay` its last stack): 0 if it isn't active, inf if it is endless."""
        instance = self.active_buffs.get(buff)
        if instance is None:
            return 0.0
        end = self.final_end(instance)
        if end is None:
            return math.inf
        return max(end - self.current_tick, 0) * TICK_SECONDS

    @property
    def hp_before_hit(self) -> float:
        # Health thresholds see the health before everything that lands in this tick (Dark Harvest, attack + on-hit).
        tick, hp = self.hp_at_tick_start
        return hp if tick == self.current_tick else self.current_hp

    def _remember_hp(self, tick: int) -> None:
        if self.hp_at_tick_start[0] != tick:
            self.hp_at_tick_start = (tick, self.current_hp)

    def _buff_clock(self, instance: BuffInstance) -> float:
        """Ticks on the buff's own clock since its last (re)application; a slowed buff's clock runs slower."""
        if instance.end is None:
            return self.current_tick - instance.applied
        return instance.duration - (instance.end - self.current_tick) * instance.rate

    def get_max_rank(self, slot: ActionType) -> int:
        if slot not in self.ability_dict:
            return 0
        ability = self.ability_dict[slot][0]
        return 1 if getattr(ability, "unranked", False) else getattr(ability, "maxrank", 0)

    def named_values(self, slot: ActionType) -> dict[str, str]:
        return self.slot_values.get(slot, {})

    def _collect_named_values(self) -> dict[ActionType, dict[str, str]]:
        containers = [(self.passive, ActionType.PASSIVE)] + self.equipment_passives
        containers += [(ability, slot) for slot, (ability, _) in self.ability_dict.items()]
        values: dict[ActionType, dict[str, str]] = defaultdict(dict)
        for slot, item in self.item_slots.items():  # an item's active and passives share its values
            values[slot] |= item.values
        for container, slot in containers:
            values[slot] |= container.values
        return dict(values)

    def formula_context(self, slot: ActionType, target: "Character | None" = None, stacks: int = 0, elapsed: float = 0.0) -> FormulaContext:
        return FormulaContext(source=self, target=target, rank=self.get_rank(slot), max_rank=self.get_max_rank(slot),
                              stacks=stacks, elapsed=elapsed, slot=slot, scenario=self.scenario, values=self,
                              distance=self.distance, center_distance=self.center_distance,
                              flight_distance=self.flight_distance, ad_to_ap=slot in self.ad_to_ap_slots)

    def buff_elapsed(self, instance: BuffInstance) -> float:
        """`elapsed` in seconds, on the same clock as `elapsed_<buff>` (Annie E's speed decays anew on a recast)."""
        return max(self._buff_clock(instance), 0.0) * TICK_SECONDS


    def buff_definition(self, name: str) -> tuple[BuffDefinition, ActionType]:
        if name not in self.buff_definitions:
            raise DataError(f"Unknown buff '{name}' for {self.name}, known: {sorted(self.buff_definitions)}")
        return self.buff_definitions[name]

    def pet_definition(self, name: str) -> tuple[Pet, ActionType]:
        if name not in self.pet_definitions:
            raise DataError(f"Unknown pet '{name}' for {self.name}, known: {sorted(self.pet_definitions)}")
        return self.pet_definitions[name]

    def rule_position(self, rule: Rule) -> str | None:
        """Where a rule sits in its container, for error messages: "rule 2", "stage 1, rule 2", "buff 'hemorrhage', rule 1"."""
        for label, rules in self._rule_lists():
            for number, candidate in enumerate(rules, 1):
                if candidate is rule:
                    return f"{label}rule {number}"
        return None

    def _rule_lists(self) -> Iterator[tuple[str, list[Rule]]]:
        yield "", self.passive.rules
        for ability, _ in self.ability_dict.values():
            yield "", ability.rules
            for number, stage in enumerate(ability.stages, 1):
                yield f"stage {number}, ", stage.rules
        for passive, _ in self.equipment_passives:
            yield "", passive.rules
        for definition, _ in self.buff_definitions.values():
            yield f"buff '{definition.name}', ", definition.rules

    def apply_buff(self, name: str, source: "Character", stacks: int, tick: int, cast: int | None = None,
                   values: dict[str, float] | None = None, against: Actor | None = None,
                   duration: float | None = None) -> BuffInstance:
        definition, slot = source.buff_definition(name)
        if duration is None:
            # Duration and interval see the applying cast's parameters, e.g. how long Tides of Blood is charged.
            duration = evaluate_formula(definition.duration, replace(source.formula_context(slot), event_values=values or {}))
        end = self._buff_end(duration, tick)
        instance = self.active_buffs.get(name)
        if instance is None:
            instance = BuffInstance(definition, source, slot, 0, tick, end, duration=end - tick if end is not None else 0,
                                    applied=tick)
            self.active_buffs[name] = instance
        elif definition.refresh:
            instance.end = end
            instance.rate = 1.0
            instance.duration = end - tick if end is not None else 0
            instance.applied = tick
        instance.stacks += stacks
        if definition.max_stacks:
            instance.stacks = min(instance.stacks, definition.max_stacks)
        if cast is not None:
            instance.cast = cast
        if values:
            instance.values = values
        instance.against = against if definition.against_trigger else None
        if name in source.pending_cooldowns:
            # Its removal starts the cooldown (start_pending_cooldown), whenever that is.
            source.cooldowns[source.pending_cooldowns[name]] = math.inf
        self._take_snapshots(instance)
        self.follow_max_hp()
        return instance

    def _take_snapshots(self, instance: BuffInstance) -> None:
        # Evaluated without the buff's own snapshot values, so `0.2 * ad` doesn't count itself on a refresh.
        instance.snapshots = {}
        context = instance.source.formula_context(instance.slot, stacks=instance.stacks)
        instance.snapshots = {
            index: self._evaluate_modifier(modifier, context)
            for index, modifier in enumerate(instance.definition.stats) if modifier.snapshot
        }

    @staticmethod
    def _buff_end(duration: float, tick: int) -> int | None:
        # 0 ends the buff after the tick it starts in; a negative duration counts as 0.
        return None if math.isinf(duration) else tick + to_ticks(max(duration, 0))

    @staticmethod
    def _decay_end(step: float, tick: int) -> int | None:
        # A stack falls on a buff update and the next step counts from there, so steps last whole updates (Rev'd up:
        # 2.5 s steps measured 2.64 s). Which update the first loss waits for depends on the game clock; not modelled.
        if math.isinf(step):
            return None
        return tick + math.ceil(to_ticks(max(step, 0)) / BUFF_UPDATE_TICKS) * BUFF_UPDATE_TICKS

    def remove_buff(self, name: str, tick: int) -> None:
        instance = self.active_buffs.pop(name, None)
        if instance:
            # The waiting cooldown belongs to whoever applied the buff, which may sit on the enemy.
            instance.source.start_pending_cooldown(name, tick)
            if instance.definition.single_use and instance.source is self:
                self._restart_cooldowns(instance.definition.replaces, tick)
        self.single_use_ends.pop(name, None)
        self.follow_max_hp()

    def _restart_cooldowns(self, slots: Iterable[ActionType], tick: int) -> None:
        # Hijack's cooldown restarts once the stolen ult is cast or the hold runs out (wiki).
        for slot in slots:
            self.cooldowns[slot] = tick + self._cooldown_ticks(slot)

    def start_pending_cooldown(self, buff: str, tick: int) -> None:
        slot = self.pending_cooldowns.pop(buff, None)
        if slot is not None:
            # Computed now, so reductions gained while the buff ran count (Vayne R during Tumble).
            self.cooldowns[slot] = tick + self._cooldown_ticks(slot)

    def remove_stacks(self, name: str, stacks: int, tick: int) -> None:
        instance = self.active_buffs.get(name)
        if instance is None:
            return
        self._lose_stacks(instance, stacks)
        if instance.stacks <= 0:
            self.remove_buff(name, tick)
        else:
            self.follow_max_hp()

    @staticmethod
    def _lose_stacks(instance: BuffInstance, count: int) -> None:
        # A snapshot keeps the stats it fixed but follows the stack count (taken as linear in the stacks).
        remaining = instance.stacks - count
        if remaining > 0 and instance.stacks > 0:
            instance.snapshots = {index: value * remaining / instance.stacks for index, value in instance.snapshots.items()}
        instance.stacks = remaining

    def expire_buff(self, name: str, end: int) -> int | None:
        """Ends the buff, or with `stack_decay` only one of its stacks; then returns the new end to schedule."""
        # A refresh moves `end`, so an end event of an older `end` is outdated and ignored.
        instance = self.active_buffs.get(name)
        if instance is None or instance.end != end:
            return None
        if instance.decays:
            return self._decay_stack(instance, end)
        self.remove_buff(name, end)
        return None

    @staticmethod
    def _decay_step(instance: BuffInstance) -> float:
        # Like the duration, the step sees the applying cast's parameters.
        context = replace(instance.source.formula_context(instance.slot, stacks=instance.stacks), event_values=instance.values)
        return evaluate_formula(instance.definition.stack_decay, context)

    def final_end(self, instance: BuffInstance) -> int | None:
        """The tick the buff is gone: with `stack_decay` the stacks left fall one step after another from `end`."""
        if instance.end is None or not instance.decays:
            return instance.end
        step = self._decay_end(self._decay_step(instance), 0)
        return None if step is None else instance.end + (instance.stacks - 1) * step

    def _decay_stack(self, instance: BuffInstance, tick: int) -> int | None:
        step = self._decay_step(instance)
        self._lose_stacks(instance, 1)
        instance.end = self._decay_end(step, tick)
        instance.rate = 1.0
        instance.duration = instance.end - tick if instance.end is not None else 0
        instance.applied = tick
        self.follow_max_hp()
        return instance.end


    def triggered_rules(self, trigger: Trigger, source: ActionType) -> list[tuple[Rule, ActionType, "Character", str | None]]:
        candidates = [(rule, slot, self, None) for container, slot in self._acting_containers() for rule in container.rules]
        candidates += [
            (rule, instance.slot, instance.source, name)
            for name, instance in self.active_buffs.items()
            for rule in instance.definition.rules
        ]
        return [
            candidate for candidate in candidates
            if candidate[0].trigger == trigger and self._passes_filter(candidate[0], source)
        ]

    def _passes_filter(self, rule: Rule, source: ActionType) -> bool:
        return rule.filter is None or rule.filter.source is None or self.slot_matches(source, rule.filter.source)

    def slot_matches(self, slot: ActionType, keys: Iterable[ActionType]) -> bool:
        # An extra ability counts as the key it sits on: cougar Takedown is a Q for Sheen, for `blocks` and lock exceptions.
        return slot in keys or self.extra_homes.get(slot) in keys

    def reset_attack(self, tick: int) -> None:
        self.cooldowns[ActionType.BA] = tick
        self.attack_start = None

    def origin(self, slot: ActionType, buff: str | None = None, active: bool = False) -> Origin:
        if slot == ActionType.BA:
            return Origin(kind=OriginKind.ATTACK, name="BA", buff=buff)
        if slot == ActionType.PASSIVE:
            return Origin(kind=OriginKind.PASSIVE, name="passive", buff=buff)
        if slot in self.summoner_names:
            return Origin(kind=OriginKind.SUMMONER, name=self.summoner_names[slot], buff=buff)
        if slot in self.item_slots:
            item = self.item_slots[slot]
            part = buff or (item.active.name if active and item.active else None)
            return Origin(kind=OriginKind.ITEM, name=item.name, buff=part)
        if slot in self.rune_slots:
            return Origin(kind=OriginKind.RUNE, name=self.rune_slots[slot].name, buff=buff)
        if slot in EXTRA_SLOTS:
            # Named by the key it sits on, like every ability; the third part tells it apart (ability / Q / takedown).
            home = self.extra_homes.get(slot, slot)
            return Origin(kind=OriginKind.ABILITY, name=home.value.upper(), buff=buff or self.ability_dict[slot][0].key)
        return Origin(kind=OriginKind.ABILITY, name=slot.value.upper(), buff=buff)

    @property
    def is_dead(self) -> bool:
        # The simulation goes on after a death to show the overkill, so health can be below 0.
        return self.current_hp <= 0

    def follow_max_hp(self) -> None:
        # A higher maximum raises current health by as much; a lower one only caps it (wiki, Health). Not a heal.
        # Health converted from another stat raises only the maximum (Crimson Pact, wiki).
        # Called when buffs change and when the clock moves (stat formulas over time).
        max_hp = self.get_stat(Stat.HP)
        converted_hp = self._converted_hp()
        gain = (max_hp - converted_hp) - (self.max_hp - self.converted_hp)
        if gain > 0 and not self.is_dead:
            self.current_hp += gain
        self.current_hp = min(self.current_hp, max_hp)
        self.max_hp = max_hp
        self.converted_hp = converted_hp

    def _converted_hp(self) -> float:
        max_hp = self.get_stat(Stat.HP)
        self.ignoring_conversions = True
        try:
            return max_hp - self.get_stat(Stat.HP)
        finally:
            self.ignoring_conversions = False

    def _healing_factor(self, tick: int) -> float:
        # Grievous Wounds doesn't stack, the strongest counts. It reduces heals and health regeneration, not shields.
        reductions = [strength for end, strength in self.status_effects.get(StatusType.GRIEVOUS_WOUNDS, []) if end > tick]
        return 1 - max(reductions, default=0)

    def cleanse(self, statuses: list[StatusType], buff_tags: list[str], tick: int) -> None:
        for status in statuses:
            self.status_effects.pop(status, None)
        for record in self.status_log:
            if record.type_ in statuses and (record.end is None or record.end > tick):
                record.end = tick
        for name, instance in list(self.active_buffs.items()):
            if set(instance.definition.tags) & set(buff_tags):
                self.remove_buff(name, tick)

    # Stasis (Zhonya's) is invulnerable and untargetable at once (wiki "Invulnerability").
    def is_untargetable(self, tick: int) -> bool:
        return self._has_status(StatusType.UNTARGETABLE, tick) or self._has_status(StatusType.STASIS, tick)

    def is_invulnerable(self, tick: int) -> bool:
        return self._has_status(StatusType.INVULNERABLE, tick) or self._has_status(StatusType.STASIS, tick)

    def _casting_resource(self) -> CostResource:
        return CASTING_RESOURCES.get(self.champion.resource_type, CostResource.NONE)

    def _max_resource(self) -> float:
        # Mana and energy share the champion's mana fields (Shen's 400 energy comes from the data).
        return self.get_stat(Stat.MANA) if self.resource != CostResource.NONE else 0

    def _pool(self, resource: CostResource) -> tuple[float, float, float]:
        """Current value, maximum and gain per regeneration tick."""
        if resource == CostResource.HEALTH:
            return self.current_hp, self.get_stat(Stat.HP), self._regen_per_tick(Stat.HP_REG, Stat.HP_REG_P)
        if resource != self.resource:
            raise DataError(f"{self.name} has no {resource.value} (uses {self.resource.value})")
        return self.current_resource, self._max_resource(), self._regen_per_tick(Stat.MANA_REG, Stat.MANA_REG_P)

    def _regen_per_tick(self, stat: Stat, base_percent: Stat) -> float:
        return self._regen_per_second(stat, base_percent) * REGEN_SECONDS

    def _regen_per_second(self, stat: Stat, base_percent: Stat) -> float:
        return self.get_base_stat(stat) * (1 + self._get_bonus_stat(base_percent)) + self._get_bonus_stat(stat)

    def main_stats(self) -> MainStats:
        lethality, armor_pen = self.get_penetration(DamageSubType.PHYSIC)
        magic_pen, magic_pen_percent = self.get_penetration(DamageSubType.MAGIC)
        has_resource = self.resource != CostResource.NONE
        return MainStats(
            hp=self.get_stat(Stat.HP), hp_regen=self._regen_per_second(Stat.HP_REG, Stat.HP_REG_P),
            resource=self.resource, resource_max=self._max_resource(),
            resource_regen=self._regen_per_second(Stat.MANA_REG, Stat.MANA_REG_P) if has_resource else 0,
            ad=self.get_stat(Stat.AD), ap=self.get_stat(Stat.AP), armor=self.get_stat(Stat.ARMOR), mr=self.get_stat(Stat.MR),
            attack_speed=self.get_stat(Stat.ATTACKSPEED_P), bonus_attack_speed=self.get_stat(Stat.BONUS_ATTACKSPEED_P),
            ability_haste=self.get_stat(Stat.ABILITY_HASTE),
            crit_chance=self.get_stat(Stat.CRIT_P), move_speed=self.get_stat(Stat.MOVESPEED),
            heal_and_shield_power=self.get_stat(Stat.HEAL_N_SHIELD_P), lethality=lethality, armor_pen_percent=armor_pen,
            magic_pen=magic_pen, magic_pen_percent=magic_pen_percent,
            life_steal=self.get_stat(Stat.LIFE_STEAL_P), omnivamp=self.get_stat(Stat.OMNIVAMP_P),
            attack_range=self.get_stat(Stat.ATTACK_RANGE), tenacity=self.get_stat(Stat.TENACITY_P),
        )

    def base_stats(self) -> BaseStats:
        has_resource = self.resource != CostResource.NONE
        return BaseStats(
            hp=self.get_base_stat(Stat.HP), hp_regen=self.get_base_stat(Stat.HP_REG),
            resource_max=self.get_base_stat(Stat.MANA) if has_resource else 0,
            resource_regen=self.get_base_stat(Stat.MANA_REG) if has_resource else 0,
            ad=self.get_base_stat(Stat.AD), armor=self.get_base_stat(Stat.ARMOR), mr=self.get_base_stat(Stat.MR),
            attack_speed=self.get_base_stat(Stat.ATTACKSPEED_P), move_speed=self.get_base_stat(Stat.MOVESPEED),
            attack_range=self.get_base_stat(Stat.ATTACK_RANGE),
        )

    @staticmethod
    def _enough(resource: CostResource, amount: float, value: float) -> bool:
        # A health cost can't kill: without more health than it costs the cast isn't possible (Dr. Mundo).
        return value > amount if resource == CostResource.HEALTH else value >= amount

    def regenerate(self, tick: int, actor: Actor) -> list[tuple[int, EffectResult]]:
        # Regeneration and shield ends between two events have no event of their own, so they are recorded here.
        results = []
        while self.last_regen_tick + REGEN_TICKS <= tick:
            self.last_regen_tick += REGEN_TICKS
            self._record_shield_ends(actor, self.last_regen_tick)
            if self.is_dead:
                continue
            pools = [CostResource.HEALTH] + ([self.resource] if self.resource != CostResource.NONE else [])
            for resource in pools:
                value, maximum, gain = self._pool(resource)
                gain = min(self._regen_gain(resource, gain, self.last_regen_tick), maximum - value)  # nothing at full
                if gain > 0:
                    self._change_pool(resource, gain)
                    result = EffectResult(source=ActionType.PASSIVE, actor=actor, target=actor, type_=EffectType.REGEN, value=gain,
                                          resource=resource, origin=Origin(kind=OriginKind.REGEN, name=resource.value))
                    results.append((self.last_regen_tick, result))
            self.record_stats(actor, self.last_regen_tick, between_events=True)
        self._record_shield_ends(actor, tick)
        return results

    def shield_total(self, tick: int) -> float:
        return sum(shield.value for shield in self.shields if shield.expires > tick and shield.value > 0)

    def record_stats(self, actor: Actor, tick: int, between_events: bool = False) -> None:
        """Logs the state if it changed; the last snapshot of a tick replaces the earlier ones."""
        log = self.stat_log
        if not self.recording_stats:
            return
        # Between events only the pools and shields change: the stats stay as the simulation last read them.
        stats = log[-1].stats if between_events and log else self.main_stats()
        if log:
            tick = max(tick, log[-1].tick)
            if log[-1].tick == tick:
                log.pop()
        resource = self.current_resource if self.resource != CostResource.NONE else 0
        shield = self.shield_total(tick)
        if log and (log[-1].current_hp, log[-1].current_resource, log[-1].shield, log[-1].stats) == (self.current_hp, resource, shield, stats):
            return
        log.append(StatSnapshot(actor=actor, tick=tick, current_hp=self.current_hp, current_resource=resource, shield=shield, stats=stats))

    def _record_shield_ends(self, actor: Actor, until: int) -> None:
        since = self.stat_log[-1].tick if self.stat_log else -1
        for expires in sorted({shield.expires for shield in self.shields if since < shield.expires <= until and shield.value > 0}):
            self.record_stats(actor, expires, between_events=True)

    def _regen_gain(self, resource: CostResource, gain: float, tick: int) -> float:
        return gain * self._healing_factor(tick) if resource == CostResource.HEALTH else gain

    def _change_pool(self, resource: CostResource, amount: float) -> None:
        if resource == CostResource.HEALTH:
            self.current_hp += amount
        else:
            self.current_resource += amount

    def ability_cost(self, slot: ActionType) -> tuple[CostResource, float] | None:
        ability = self.ability_dict[slot][0] if slot in self.ability_dict else None
        if ability is None or ability.cost_resource == CostResource.NONE:
            return None
        return ability.cost_resource, evaluate_formula(ability.cost, self.formula_context(slot))

    def resource_ready(self, slot: ActionType, tick: int) -> int:
        """The first tick from `tick` on with enough resource for the slot's cost, counting regeneration."""
        cost = self.ability_cost(slot)
        if cost is None or math.isinf(tick):
            return tick
        resource, amount = cost
        value, maximum, gain = self._pool(resource)
        if not self._enough(resource, amount, maximum) or (gain <= 0 and not self._enough(resource, amount, value)):
            raise ComboError(f"{slot.value} costs {amount:.0f} {resource.value}, {self.name} can never have that much")
        regen_tick = self.last_regen_tick + REGEN_TICKS
        while regen_tick <= tick:
            value, regen_tick = min(maximum, value + self._regen_gain(resource, gain, regen_tick)), regen_tick + REGEN_TICKS
        while not self._enough(resource, amount, value):
            value = min(maximum, value + self._regen_gain(resource, gain, regen_tick))
            tick, regen_tick = regen_tick, regen_tick + REGEN_TICKS
        return tick

    def pay_cost(self, resource: CostResource, amount: float, source: ActionType, actor: Actor, origin: Origin | None = None) -> EffectResult:
        value, _, _ = self._pool(resource)
        if amount > 0 and not self._enough(resource, amount, value):
            raise ComboError(f"Not enough {resource.value} for {source.value}: it costs {amount:.0f}, {self.name} has {value:.0f}")
        self._change_pool(resource, -amount)
        return EffectResult(source=source, actor=actor, target=actor, type_=EffectType.COST, value=amount, resource=resource, origin=origin)

    def _cost_event(self, action: Action) -> list[RuleEvent]:
        # Checked when the cast starts, paid when it ends, so an interrupted cast costs nothing.
        ability = self.ability_dict[action.action_type][0]
        if ability.cost_resource == CostResource.NONE:
            return []
        pay = PayCostAction(type_=RuleActionType.PAY_COST, props=PayCostProps(resource=ability.cost_resource, amount=ability.cost))
        return [RuleEvent(rule=Rule(actions=[pay]), slot=action.action_type, owner=action.actor, target=action.target)]

    def lock(self, until: int, exceptions: set[ActionType], casting: ActionType | None = None) -> None:
        # Locks add up instead of replacing each other: a windup cancel during a dash doesn't cut the dash short.
        self.locks = [lock for lock in self.locks if lock.until > self.current_tick] + [Lock(until, exceptions, casting)]

    def cut_lock(self, until: int, tick: int) -> None:
        """An interrupted windup, channel or dash: its lock (the one ending at `until`) ends now."""
        self.locks = [lock._replace(until=tick) if lock.until == until else lock for lock in self.locks]

    def status_applied(self, statuses: Iterable[StatusType], tick: int) -> bool:
        """Whether one of the statuses landed in this tick (an interrupt reacts only to a CC that lands meanwhile)."""
        return any(self.status_applied_ticks.get(status) == tick for status in statuses)


    def get_base_stat(self, stat: Stat) -> float:
        if stat == Stat.ATTACKSPEED_P:
            return self.champion.attackspeed  # its growth per level is bonus attack speed
        stat_name = stat.value
        base_value = getattr(self.champion, stat_name, None)
        if base_value is None:
            return 0    
        scaling_attr = f"{stat_name}_per_lvl"
        scaling_value = getattr(self.champion, scaling_attr, 0)
        return base_value + scaling_value * stat_growth(self.level)

    def _get_bonus_stat(self, stat: Stat) -> float:
        values = self._item_values(stat)
        percents = []
        # A modifier formula evaluates all stats, including the one being modified. The guard stops that recursion.
        if stat not in self.evaluating_stat:
            self.evaluating_stat.add(stat)
            try:
                values += self._modifier_values(stat)
                percents = self._modifier_values(stat, mode=StatMode.PERCENT)
            finally:
                self.evaluating_stat.discard(stat)
        if percents and stat in MULTIPLICATIVE_STATS | COMPOUNDING_STATS:
            raise DataError(f"A percent modifier on '{stat.value}' isn't possible, it already stacks by multiplying")
        if stat in MULTIPLICATIVE_STATS:
            # Percent penetration from several sources stacks multiplicatively (Darius E notes).
            return 1 - math.prod(1 - value for value in values)
        if stat in COMPOUNDING_STATS:
            return math.prod(1 + value for value in values) - 1
        flat = sum(values) + self._adaptive_share(stat) + self._bonus_growth(stat)
        # Percent modifiers scale the whole bonus, buffs included, and add up among themselves (Fishbones).
        return flat * (1 + sum(percents))

    def _item_values(self, stat: Stat) -> list[float]:
        return [item.stats[stat] for item in self.items if stat in item.stats]

    def get_item_growth_attackspeed(self) -> float:
        """The bonus attack speed from item stats and level growth alone, without runes, passives and buffs."""
        return sum(self._item_values(Stat.ATTACKSPEED_P)) + self._bonus_growth(Stat.ATTACKSPEED_P)

    def _bonus_growth(self, stat: Stat) -> float:
        # Attack speed growth per level counts as bonus attack speed, unlike the growth of other stats.
        return self.champion.attackspeed_per_lvl * stat_growth(self.level) if stat == Stat.ATTACKSPEED_P else 0

    def _adaptive_share(self, stat: Stat) -> float:
        if stat not in (Stat.AD, Stat.AP) or self.choosing_adaptive:
            return 0
        force = self._get_bonus_stat(Stat.AF)
        if not force or self._adaptive_stat() != stat:
            return 0
        return force * ADAPTIVE_AD_RATIO if stat == Stat.AD else force

    def _adaptive_stat(self) -> Stat:
        # Compares bonus AD and AP without the champion's own passive and abilities (wiki). Simplified: the wiki counts
        # e.g. the part of Veigar's stacks that Rabadon's Deathcap adds (docs/league-mechanics.md).
        self.choosing_adaptive = True
        try:
            ad, ap = self._adaptive_basis(Stat.AD), self._adaptive_basis(Stat.AP)
        finally:
            self.choosing_adaptive = False
        if ad != ap:
            return Stat.AD if ad > ap else Stat.AP
        return Stat.AD if self._adaptive_type("adaptive force") == AdaptiveType.PHYSICAL else Stat.AP

    def _adaptive_type(self, purpose: str) -> AdaptiveType:
        if self.champion.adaptive_type is None:
            raise DataError(f"{self.name} has no adaptive type, so {purpose} can't choose between physical and magic")
        return self.champion.adaptive_type

    def resolve_damage_sub_type(self, sub_type: DamageSubType) -> DamageSubType:
        # Adaptive damage (Dark Harvest, Summon Aery, Press the Attack, ...) compares the stat totals, unlike adaptive
        # force with all of them counted. Electrocute and Arcane Comet compare their formula's parts, entered as rules.
        if sub_type != DamageSubType.ADAPTIVE:
            return sub_type
        bonus_ad, ap = self._get_bonus_stat(Stat.AD), self.get_stat(Stat.AP)
        if bonus_ad != ap:
            return DamageSubType.PHYSIC if bonus_ad > ap else DamageSubType.MAGIC
        physical = self._adaptive_type("adaptive damage") == AdaptiveType.PHYSICAL
        return DamageSubType.PHYSIC if physical else DamageSubType.MAGIC

    def crit_source(self) -> "Character":
        """Whose crit chance and crit damage this unit's crits use (a pet's are its owner's)."""
        return self

    def _adaptive_basis(self, stat: Stat) -> float:
        values = [item.stats[stat] for item in self.items if stat in item.stats]
        flat = sum(values) + sum(self._modifier_values(stat, exclude_slots=CHAMPION_SLOTS))
        return flat * (1 + sum(self._modifier_values(stat, exclude_slots=CHAMPION_SLOTS, mode=StatMode.PERCENT)))

    def _modifier_values(self, stat: Stat, exclude_slots: set[ActionType] = frozenset(),
                         mode: StatMode = StatMode.FLAT) -> list[float]:
        return [
            fixed if fixed is not None else self._evaluate_modifier(modifier, context)
            for modifier, context, fixed, slot in self._active_modifiers()
            if modifier.stat == stat and modifier.mode == mode and slot not in exclude_slots
            and not (modifier.conversion and self.ignoring_conversions)
        ]

    def _active_modifiers(self) -> Iterator[tuple[StatModifier, FormulaContext | None, float | None, ActionType]]:
        """Modifier, the context to evaluate it in, or its fixed value (snapshot), and the slot it belongs to."""
        for container, slot in self._acting_containers():
            for modifier in container.stats:
                yield modifier, self.formula_context(slot), None, slot
        for instance in self.active_buffs.values():
            for index, modifier in enumerate(instance.definition.stats):
                if modifier.snapshot:
                    if index in instance.snapshots:
                        yield modifier, None, instance.snapshots[index], instance.slot
                    continue
                context = instance.source.formula_context(instance.slot, stacks=instance.stacks, elapsed=self.buff_elapsed(instance))
                yield modifier, context, None, instance.slot

    def _evaluate_modifier(self, modifier: StatModifier, context: FormulaContext) -> float:
        if not modifier.conversion:
            return evaluate_formula(modifier.formula, context)
        # A conversion only sees stats without conversions, so two of them can't feed each other (Vladimir's passive).
        # The formula reads its source's (and target's) stats, which may be another character than the bearer (a debuff).
        readers = [reader for reader in {self, context.source, context.target} if isinstance(reader, Character)]
        outer = [reader.ignoring_conversions for reader in readers]
        for reader in readers:
            reader.ignoring_conversions = True
        try:
            return evaluate_formula(modifier.formula, context)
        finally:
            for reader, flag in zip(readers, outer):
                reader.ignoring_conversions = flag


    def get_stat(self, stat: Stat) -> float:
        if stat == Stat.BONUS_ATTACKSPEED_P:
            return self._get_bonus_stat(Stat.ATTACKSPEED_P)
        if stat == Stat.ATTACKSPEED_P:
            return self._get_attackspeed()
        if stat == Stat.MOVESPEED:
            return self._get_movespeed()
        
        result = self.get_base_stat(stat) + self._get_bonus_stat(stat)
        return result

    def _get_movespeed(self) -> float:
        flat = self.get_base_stat(Stat.MOVESPEED) + self._get_bonus_stat(Stat.MOVESPEED)
        raw = flat * (1 + self._get_bonus_stat(Stat.MOVESPEED_P)) * self._get_slow_value()
        return soft_cap_movespeed(raw)

    def _get_attackspeed(self) -> float:
        result = self.champion.attackspeed + self.champion.attackspeed_ratio * self._get_bonus_stat(Stat.ATTACKSPEED_P)
        return clamp_attackspeed(result * self._get_cripple_value())
    
    def get_penetration(self, dmg_sub_type: DamageSubType) -> tuple[float, float]:
        if dmg_sub_type == DamageSubType.PHYSIC:
            flat_pen = self._get_bonus_stat(Stat.LETHALITY)
            percent_pen = self._get_bonus_stat(Stat.ARMOR_PEN_P)
        elif dmg_sub_type == DamageSubType.MAGIC:
            flat_pen = self._get_bonus_stat(Stat.MAGIC_PEN)
            percent_pen = self._get_bonus_stat(Stat.MAGIC_PEN_P)
        else:
            flat_pen = 0
            percent_pen = 0
        return (flat_pen, percent_pen)
    
    def _get_resistance(self, dmg_sub_type: DamageSubType) -> float:
        if dmg_sub_type == DamageSubType.PHYSIC:
            return self.get_stat(Stat.ARMOR)
        elif dmg_sub_type == DamageSubType.MAGIC:
            return self.get_stat(Stat.MR)
        else:
            return 0
        
    def _cc_duration_factor(self) -> float:
        # Tenacity from several sources stacks multiplicatively, like percent penetration.
        return 1 - self.get_stat(Stat.TENACITY_P)
        
    def _get_slow_value(self) -> float:
        return 1 - max(self._status_strengths(StatusType.SLOW, self.current_tick), default=0)

    def _get_cripple_value(self) -> float:
        return math.prod(1 - strength for strength in self._status_strengths(StatusType.CRIPPLE, self.current_tick))

    # Expired statuses stay in the list: every check filters by its tick, so checking a later tick deletes nothing early.
    def _status_strengths(self, status: StatusType, tick: int) -> list[float]:
        return [strength for end, strength in self.status_effects.get(status, []) if end > tick]

    def _has_status(self, status: StatusType, tick: int) -> bool:
        return bool(self._status_strengths(status, tick))

    def is_blinded(self, tick: int) -> bool:
        return self._has_status(StatusType.BLIND, tick)

    def _wait_out(self, statuses: Iterable[StatusType], tick: int) -> int:
        """The latest end of the statuses still running at `tick`, or `tick` if none is."""
        return max([end for status in statuses for end, _ in self.status_effects.get(status, []) if end > tick], default=tick)



        
    def _calculate_damage(self, damage: ProcessedDamageProperties) -> tuple[float, float, float]:
        # Damage never heals. The dealer's modifiers belong to the raw damage, so they don't count as negative mitigation.
        value = max(damage.value, 0) * damage.dealt_factor
        resistance = self._get_resistance(damage.dmg_sub_type)
        resistance -= (resistance * damage.percent_pen)
        resistance -= damage.flat_pen
        resistance = max(resistance, 0)
        result = value * (100 / (resistance + 100))
        if damage.dmg_sub_type != DamageSubType.TRUE:
            # True damage isn't amplified (wiki: Hemoplague, probably an old state of the ability).
            result *= 1 + self.get_stat(Stat.DAMAGE_TAKEN_P)
        return result, value, value - result

    def _damage_block(self, damage: float, component: QueueComponent, tick: int) -> float:
        """The flat reduction of the first damage block that still blocks this cast; it uses up one stack."""
        for name, instance in list(self.active_buffs.items()):
            block = instance.definition.damage_block
            if block is None or instance.against not in (None, component.actor):
                continue
            # Once per cast instance (wiki Bone Plating); damage without a cast counts as its own.
            if component.cast is not None:
                if component.cast in instance.blocked_casts:
                    continue
                instance.blocked_casts.add(component.cast)
            amount = evaluate_formula(block, instance.source.formula_context(instance.slot, stacks=instance.stacks))
            self.remove_stacks(name, 1, tick)
            return min(max(amount, 0), damage)
        return 0
    

    def _use_shields(self, damage: float, target: Actor) -> tuple[float, list[EffectResult]]:
        results = []
        for i, (exp, shield_val, source, actor, origin) in enumerate(self.shields):
            if damage <= 0:
                break
            if shield_val <= 0:
                continue
            absorbed = min(damage, shield_val)
            self.damage_shielded += absorbed
            damage -= absorbed
            self.shields[i] = ShieldInstance(exp, shield_val - absorbed, source, actor, origin)
            results.append(EffectResult(
                source=source,
                actor=actor,
                target=target,
                type_=EffectType.SHIELD,
                value=absorbed,
                origin=origin
            ))
        return damage, results


    def _apply_heals(self, components: list[QueueComponent], tick: int | None = None) -> list[EffectResult]:
        total_heal = 0
        missing_hp = 0 if self.is_dead else self.get_stat(Stat.HP) - self.current_hp
        factor = self._healing_factor(self.current_tick if tick is None else tick)
        results = []
        for component in components:
            try:
                assert isinstance(component.props, ProcessedHealProperties), "Heal component must have ProcessedHealProperties"
                raw_heal = max(component.props.value, 0)  # a heal never damages
                reduced = raw_heal * factor
                heal = min(reduced, max(missing_hp - total_heal, 0))
                total_heal += heal
                results.append(EffectResult(
                    source=component.source,
                    actor=component.actor,
                    target=component.target,
                    type_=EffectType.HEAL,
                    value=heal,
                    raw=raw_heal,
                    overheal=reduced - heal,
                    origin=component.origin
                ))
            except Exception as error:
                raise located(error, action_type=component.source, actor=component.actor, origin=component.origin)
        self.healed += total_heal
        self.current_hp += total_heal
        return results
    

    def _apply_shields(self, components: list[QueueComponent], tick: int) -> None:
        self.shields = [shield for shield in self.shields if shield[0] > tick and shield[1] > 0]
        for component in components:
            try:
                assert isinstance(component.props, ProcessedShieldProperties), "Shield component must have ProcessedShieldProperties"
                value = component.props.value
                if component.props.stack:
                    value += self._take_shield(component.source, component.actor)
                value = min(value, component.props.cap)
                self.shields.append(ShieldInstance(component.props.duration + tick, value, component.source, component.actor, component.origin))
            except Exception as error:
                raise located(error, action_type=component.source, actor=component.actor, origin=component.origin)
        self.shields.sort(key=lambda shield: (shield[0], shield[1]))
    

    def _take_shield(self, source: ActionType, actor: Actor) -> float:
        """Removes the active shield this slot and actor gave and returns what is left of it, for a stacking shield."""
        for shield in self.shields:
            if shield.source == source and shield.actor == actor:
                self.shields.remove(shield)
                return shield.value
        return 0

    def _apply_damages(self, components: list[QueueComponent], tick: int) -> tuple[list[QueueComponent], list[EffectResult]]:
        # Invulnerable drops every damage, DoTs already on the bearer too, so nothing triggers from it or vamps.
        if not components or self.is_invulnerable(tick):
            return [], []
        total_damage = 0
        vamps = []
        results = []
        for component in components:
            try:
                assert isinstance(component.props, ProcessedDamageProperties), "Damage component must have ProcessedDamageProperties"
                if component.props.execute:
                    # Only down to `min_health`: a dummy at 1 HP would stay below The Collector's threshold forever.
                    damage = raw_dmg = health_damage = max(self.current_hp - total_damage - max(self.min_health, 0), 0)
                    mitigated, shield_results = 0, []
                else:
                    damage, raw_dmg, mitigated = self._calculate_damage(component.props)
                    # After resistances and percent modifiers, before shields (wiki Bone Plating: post-mitigation damage).
                    block = self._damage_block(damage, component, tick)
                    damage, mitigated = damage - block, mitigated + block
                    health_damage, shield_results = self._use_shields(damage, component.target)
                total_damage += health_damage
                results.append(EffectResult(
                    source=component.source,
                    actor=component.actor,
                    target=component.target,
                    type_=EffectType.DAMAGE,
                    value=health_damage,
                    raw=raw_dmg,
                    mitigated=mitigated,
                    damage_sub_type=component.props.dmg_sub_type,
                    origin=component.origin,
                    dmg_tags=component.props.tags,
                    cast=component.cast
                ))
                results.extend(shield_results)
                if component.props.vamp > 0:
                    vamp = damage * component.props.vamp
                    vamps.append(QueueComponent(
                        source=component.source,
                        actor=component.actor,
                        target=component.actor,
                        type_=EffectType.HEAL,
                        props=ProcessedHealProperties(value=vamp),
                        origin=component.origin
                    ))
                if component.props.omnivamp > 0:
                    vamps.append(QueueComponent(
                        source=component.source,
                        actor=component.actor,
                        target=component.actor,
                        type_=EffectType.HEAL,
                        props=ProcessedHealProperties(value=damage * component.props.omnivamp),
                        origin=Origin(kind=OriginKind.VAMP, name="omnivamp")
                    ))
                if component.props.life_steal > 0:
                    vamps.append(QueueComponent(
                        source=component.source,
                        actor=component.actor,
                        target=component.actor,
                        type_=EffectType.HEAL,
                        props=ProcessedHealProperties(value=damage * component.props.life_steal),
                        origin=Origin(kind=OriginKind.VAMP, name="life steal")
                    ))
            except Exception as error:
                raise located(error, action_type=component.source, actor=component.actor, origin=component.origin)
        self.damage_taken += total_damage
        self.current_hp = max(self.current_hp - total_damage, self.min_health)
        return vamps, results



    def _apply_costs(self, components: list[QueueComponent]) -> list[EffectResult]:
        results = []
        for component in components:
            assert isinstance(component.props, ProcessedCostProperties), "Cost component must have ProcessedCostProperties"
            results.append(self.pay_cost(component.props.resource, component.props.value, component.source, component.actor, component.origin))
        return results


    def _apply_status_effects(self, components: list[QueueComponent], tick: int) -> None:
        tenacity_affected = {StatusType.BERSERK, StatusType.BLIND, StatusType.CHARM, StatusType.CRIPPLE, StatusType.DISARM,
                             StatusType.FLEE, StatusType.GROUND, StatusType.POLYMORPH, StatusType.ROOT, StatusType.SILENCE,
                             StatusType.SLEEP, StatusType.SLOW, StatusType.STUN, StatusType.SUSPENSION, StatusType.TAUNT}
        for component in components:
            try:
                assert isinstance(component.props, ProcessedStatusProperties), "Status component must have ProcessedStatusProperties"
                duration = component.props.duration
                if component.props.type_ in tenacity_affected:
                    duration = self._apply_tenacity(duration)
                expiration = tick + duration
                self.status_effects[component.props.type_].append((expiration, component.props.strength))
                self.status_applied_ticks[component.props.type_] = tick
                self.status_log.append(StatusRecord(component.props.type_, tick, None if math.isinf(expiration) else expiration,
                                                    component.props.strength, component.actor, component.origin))
            except Exception as error:
                raise located(error, action_type=component.source, actor=component.actor, origin=component.origin)


    def _apply_tenacity(self, duration: int) -> int:
        # Tenacity can't reduce a CC below 0.3 seconds, but a CC that is already shorter stays as it is.
        if math.isinf(duration):
            return duration
        min_duration = min(duration, to_ticks(0.3))
        return max(min_duration, math.ceil(self._cc_duration_factor() * duration))



    def _usable_during_cc(self, slot: ActionType) -> bool:
        return slot in self.ability_dict and getattr(self.ability_dict[slot][0], "usable_during_cc", False)

    def check_action_delay(self, action_type: ActionType, tick: int) -> int:
        """The first tick from `tick` on when the slot can start, counting its cost."""
        # A pending recast ignores the cooldown and costs nothing, but only if it can start inside its window;
        # otherwise it starts over as a first cast.
        recast = self.recast_window(action_type)
        if recast is not None:
            earliest, window_end = recast
            ready = self._action_delay(action_type, max(tick, earliest))
            if ready <= window_end:
                return ready
        ready = self._action_delay(action_type, max(tick, self.cooldown_end(action_type)))
        return self.resource_ready(action_type, ready)

    def cooldown_end(self, slot: ActionType) -> int:
        if slot != ActionType.BA or self.attack_start is None:
            return self.cooldowns[slot]
        # Attack speed lost during the attack timer stretches it to a full attack time at the new speed; attack speed
        # gained only counts from the next attack (practice tool, Tristana Q, 4 tests; docs/league-mechanics.md).
        return max(self.cooldowns[slot], self.attack_start + to_ticks(1 / self._get_attackspeed()))

    def recast_window(self, slot: ActionType) -> tuple[int, int] | None:
        if slot not in self.recasts:
            return None
        recast = self.recasts[slot]
        ability = self.ability_dict[slot][0]
        stage, context = ability.stages[recast.stage], self.formula_context(slot)
        earliest = recast.previous_cast + to_ticks(evaluate_formula(stage.recast_delay, context))
        window = evaluate_formula(stage.recast_window, context)
        opened = recast.first_cast if ability.recast_window_from == RecastFrom.FIRST else recast.previous_cast
        return earliest, math.inf if math.isinf(window) else opened + to_ticks(window)

    def _action_delay(self, action_type: ActionType, tick: int) -> int:
        requested = tick
        for lock in self.locks:
            if not self.slot_matches(action_type, lock.exceptions) and \
                    not self.usable_during_cast(action_type, lock.casting, requested):
                tick = max(tick, lock.until)
        for instance in self.active_buffs.values():
            if self.slot_matches(action_type, instance.definition.blocks):
                end = self.final_end(instance)
                tick = max(tick, math.inf if end is None else end)

        tick = self._wait_out((StatusType.STASIS, StatusType.SUPPRESSION), tick)
        if self._usable_during_cc(action_type):
            return tick
        tick = self._wait_out((StatusType.STUN, StatusType.SUSPENSION, StatusType.SLEEP, StatusType.AIRBORNE), tick)
        # Dashes can't start while rooted or grounded (wiki, Dash); one already under way goes on (only airborne stops it).
        if self._next_stage_dashes(action_type, tick):
            tick = self._wait_out((StatusType.ROOT, StatusType.GROUND), tick)
        # Taunt and berserk force attacks on the source, which in a 1v1 is the target anyway.
        if action_type == ActionType.BA:
            tick = self._wait_out((StatusType.DISARM, StatusType.CHARM, StatusType.FLEE, StatusType.POLYMORPH), tick)
        # Only the mobility summoner spells (Flash, Teleport, ...) are blocked, and none of them deal damage.
        if action_type in SLOT_COOLDOWN_REDUCTION or action_type in EXTRA_SLOTS:
            tick = self._wait_out((StatusType.BERSERK, StatusType.CHARM, StatusType.FLEE, StatusType.POLYMORPH,
                                   StatusType.SILENCE, StatusType.TAUNT), tick)
        return tick



    def _next_stage_dashes(self, slot: ActionType, tick: int) -> bool:
        stage = self.stage_at(slot, tick)
        return stage is not None and stage.dash is not None

    def usable_during_cast(self, slot: ActionType, casting: ActionType | None, tick: int) -> bool:
        """Whether the slot's stage may start during the cast time or windup of `casting` (None: another lock); never during its own."""
        if casting is None or casting == slot:
            return False
        stage = self.stage_at(slot, tick)
        return stage is not None and stage.usable_during_casts

    def stage_at(self, slot: ActionType, tick: int) -> Stage | None:
        """The stage a cast of the slot at this tick would use; None for slots without stages."""
        if slot not in self.ability_dict or not self.ability_dict[slot][0].stages:
            return None
        return self.ability_dict[slot][0].stages[self._stage_index(slot, tick)]

    def do_action(self, action: Action, tick: int, target: "Character | None" = None) -> ActionEffect:
        if action.action_type == ActionType.BA:
            return self._basic_attack(action, tick)
        elif action.action_type in self.ability_dict:
            return self._do_ability(action, tick, target)
        elif action.action_type in self.item_slots:
            raise ComboError(f"{self.item_slots[action.action_type].name} has no active")
        else:
            raise NotImplementedError(f"ActionType '{action.action_type}' not implemented in do_action()")



    def _basic_attack(self, action: Action, tick: int) -> ActionEffect:
        attack_time = 1 / self._get_attackspeed()
        self.cooldowns[ActionType.BA] = tick + to_ticks(attack_time)
        self.attack_start = tick
        windup_ticks = to_ticks(self.windup_time(attack_time))
        event = self._basic_attack_event(action)
        return ActionEffect(tick=tick + windup_ticks, rule_events=[event], windup_cancel=self._windup_cancels())

    def windup_time(self, attack_time: float) -> float:
        """Seconds until the attack launches (wiki, Attack speed#Windup).

        The windup scales with the attack time; a windup modifier other than 1 scales only that change. The base is the
        windup at the base attack speed, and level growth counts as bonus attack speed, so the modifier matters from level 2.
        """
        percent, modifier = self.champion.attack_windup, self.champion.windup_modifier
        base_windup = percent / self.champion.attackspeed
        return base_windup + modifier * (attack_time * percent - base_windup)

    def _windup_cancels(self) -> set[ActionType]:
        return {
            slot
            for instance in self.active_buffs.values() if instance.source is self
            for slot in instance.definition.windup_cancel
        }

    def _basic_attack_event(self, action: Action) -> RuleEvent:
        # The damage is chosen at the start, blind and the missile at the launch (Simulation._launch).
        event = RuleEvent(rule=self._default_attack_rule(), slot=ActionType.BA, owner=action.actor, target=action.target,
                          crit=action.crit, attack=True)
        replaced = self._attack_damage_override()
        if replaced is None:
            return event
        instance, attack_damage = replaced
        # The event keeps the `ba` slot (on-hit source, results), its formulas read the buff (Sylas' PassiveDamage).
        return replace(event, rule=self._attack_damage_rule(attack_damage), bearer=action.actor,
                       buff=instance.definition.name, formula_slot=instance.slot, crit_damage=attack_damage.crit_damage)

    def _attack_damage_override(self) -> tuple[BuffInstance, AttackDamage] | None:
        overrides = [(instance, instance.definition.attack_damage) for instance in self.active_buffs.values()
                     if instance.definition.attack_damage]
        return overrides[-1] if overrides else None

    def _default_attack_rule(self) -> Rule:
        return self._attack_damage_rule(AttackDamage(amount="ad"))

    def _attack_damage_rule(self, attack_damage: AttackDamage) -> Rule:
        damage = DamageAction(type_=RuleActionType.DAMAGE, props=DamageProps(
            target=Target.TARGET,
            amount=attack_damage.amount,
            dmg_type=attack_damage.dmg_type,
            dmg_sub_type=attack_damage.dmg_sub_type,
            can_crit=attack_damage.can_crit
        ))
        return self.attack_rule([damage])
    

    def _do_ability(self, action: Action, tick: int, target: "Character | None") -> ActionEffect:
        ability, rank = self.ability_dict[action.action_type]
        if rank == 0:
            raise ComboError(f"{self.name} has no points in {ability.name} ({action.action_type.value.upper()})")
        if not ability.stages or (self.require_validated and not ability.validated):
            raise NotEnteredError(f"{self.name} {action.action_type.value.upper()} is not entered yet")
        return self._cast_stage(action, ability, tick, target)

    def _cast_stage(self, action: Action, ability: Ability, tick: int, target: "Character | None") -> ActionEffect:
        slot = action.action_type
        context = self.formula_context(slot)
        index = self._stage_index(slot, tick)
        stage = ability.stages[index]
        cast_ticks = to_ticks(evaluate_formula(stage.cast_time or ability.cast_time, context))
        if index + 1 < len(ability.stages):
            first_cast = tick if index == 0 else self.recasts[slot].first_cast
            self.recasts[slot] = Recast(stage=index + 1, previous_cast=tick, first_cast=first_cast)
        else:
            self.recasts.pop(slot, None)
        params = self._cast_params(ability, action)
        channel_seconds = evaluate_formula(stage.channel.duration, replace(context, event_values=params)) if stage.channel else 0
        cooldown_from_end = False
        if index == 0 or ability.cooldown_from != CooldownStage.FIRST:
            cooldown_from_end = self._start_cooldown(ability, slot, tick, cast_ticks, params, to_ticks(channel_seconds))
        outcome = self._outcome(action, stage)
        events = [RuleEvent(rule=rule, slot=slot, owner=action.actor, target=action.target, values=params)
                  for rule in stage.rules if rule.outcome in (None, outcome)]
        on_cast_end = [event for event in events if event.rule.trigger not in STAGE_END_TRIGGERS]
        on_arrival = [event for event in events if event.rule.trigger == Trigger.ON_DASH_END]
        cast_end = tick + cast_ticks
        dash = self._start_dash(action, stage, cast_end, on_arrival, target) if stage.dash else None
        channel = self._start_channel(action, stage, events, cast_end, channel_seconds, cooldown_from_end) if stage.channel else None
        # The cost is paid when the cast time ends, so a broken channel refunds nothing.
        cost = self._cost_event(action) if index == 0 else []
        buff_ends = self._end_single_use(slot, index + 1 == len(ability.stages), cast_end)
        return ActionEffect(tick=cast_end, rule_events=cost + on_cast_end, dash=dash, channel=channel, stage=index,
                            buff_ends=buff_ends)

    def _end_single_use(self, slot: ActionType, last_stage: bool, cast_end: int) -> list[str]:
        """Moves the end of the single-use buffs that put this ability on a key: to the end of its last stage's cast time,
        or to the end of the window for its next stage. Returns the buffs whose end moved, for the queue."""
        stage_end = cast_end if last_stage else self.recast_window(slot)[1]
        moved = []
        for name, instance in self.active_buffs.items():
            keys = instance.definition.replaces.values()
            if not instance.definition.single_use or instance.source is not self or \
                    slot not in {self.extra_slots[key] for key in keys}:
                continue
            own_end = self.single_use_ends.setdefault(name, instance.end)
            end = min(math.inf if own_end is None else own_end, stage_end)
            instance.end = None if math.isinf(end) else int(end)
            if instance.end is not None:
                moved.append(name)
        return moved

    def _start_channel(self, action: Action, stage: Stage, events: list[RuleEvent], start: int, seconds: float,
                       cooldown_from_end: bool) -> ChannelEnd:
        end = start + to_ticks(seconds)
        self.lock(end, set(stage.channel.exceptions))
        return ChannelEnd(owner=action.actor, target=action.target, slot=action.action_type, start=start, end=end,
                          duration=seconds, release=stage.channel.release, exceptions=set(stage.channel.exceptions),
                          rule_events=[event for event in events if event.rule.trigger == Trigger.ON_CHANNEL_END],
                          interrupt_events=[event for event in events if event.rule.trigger == Trigger.ON_CHANNEL_INTERRUPT],
                          cooldown_from_end=cooldown_from_end)

    def _start_cooldown(self, ability: Ability, slot: ActionType, tick: int, cast_ticks: int, params: dict[str, float],
                        channel_ticks: int = 0) -> bool:
        """Starts the cooldown; True if it counts from the end of the stage's channel."""
        # Only the first cast pays; a recast with a cost of its own pays it with a PayCost rule.
        cooldown_ticks = self._cooldown_ticks(slot)
        start = tick if ability.cooldown_starts_on_cast else tick + cast_ticks + channel_ticks
        from_channel_end = channel_ticks > 0 and not ability.cooldown_starts_on_cast
        recast = self.recast_window(slot)
        if ability.cooldown_from == CooldownStage.LAST and recast is not None:
            # A pending recast ignores the cooldown, so counting from the window's end is right if it runs out.
            from_channel_end = from_channel_end and start >= recast[1]
            start = max(start, recast[1])
        self.cooldowns[slot] = start + cooldown_ticks
        if ability.cooldown_starts_after:
            self._defer_cooldown(ability.cooldown_starts_after, slot, cooldown_ticks, tick + cast_ticks, params)
            from_channel_end = False
        return from_channel_end

    def end_channel_early(self, channel: ChannelEnd, tick: int) -> None:
        """A CC broke the channel: the lock ends now, and a cooldown counted from its end starts now."""
        self.cut_lock(channel.end, tick)
        if channel.cooldown_from_end:
            self.cooldowns[channel.slot] -= channel.end - tick

    def cancel_windup(self, launch: int, tick: int) -> None:
        # The attack never happened: the attack timer starts over with the next attack.
        self.cut_lock(launch, tick)
        self.reset_attack(tick)

    def windup_uncancellable(self) -> bool:
        return any(instance.definition.uncancellable_windup for instance in self.active_buffs.values())

    def _start_dash(self, action: Action, stage: Stage, start: int, on_arrival: list[RuleEvent],
                    target: "Character | None") -> DashEnd:
        # The target counts for the distance: Pounce leaps twice as far at a Hunted target.
        context = self.formula_context(action.action_type, target)
        speed = evaluate_formula(stage.dash.speed, context)
        if speed <= 0:
            raise DataError(f"The dash of {action.action_type.value} needs a speed above 0, got {speed:g}")
        end = start + to_ticks(evaluate_formula(stage.dash.distance, context) / speed)
        self.lock(end, set(stage.dash.exceptions))
        return DashEnd(owner=action.actor, target=action.target, slot=action.action_type, start=start, end=end,
                       rule_events=on_arrival)

    def _stage_index(self, slot: ActionType, tick: int) -> int:
        recast = self.recast_window(slot)
        if recast is not None and recast[0] <= tick <= recast[1]:
            return self.recasts[slot].stage
        return 0

    @staticmethod
    def _outcome(action: Action, stage: Stage) -> str | None:
        if action.outcome is None:
            return stage.outcomes[0] if stage.outcomes else None
        if action.outcome not in stage.outcomes:
            raise ComboError(f"Outcome '{action.outcome}' is not possible for {action.action_type}, choose one of {stage.outcomes}")
        return action.outcome


    def _cooldown_ticks(self, slot: ActionType) -> int:
        return to_ticks(self.get_cooldown(slot))

    def get_cooldown(self, slot: ActionType) -> float:
        if slot not in self.ability_dict:
            raise DataError(f"{slot.value} has no cooldown")
        ability = self.ability_dict[slot][0]
        return evaluate_formula(ability.cooldown, self.formula_context(slot)) * self.get_cooldown_multiplier(slot)

    def get_cooldown_multiplier(self, slot: ActionType) -> float:
        if slot in SUMMONER_SLOTS:
            return 100 / (100 + self._get_bonus_stat(Stat.SUMMONER_HASTE))
        if slot in ITEM_SLOTS:
            return 1  # only item haste would shorten it, and nothing gives that today
        haste = 100 / (100 + self._get_bonus_stat(Stat.ABILITY_HASTE))
        reduction = 1 - (self.get_stat(SLOT_COOLDOWN_REDUCTION[slot]) if slot in SLOT_COOLDOWN_REDUCTION else 0)
        return haste * reduction

    def _defer_cooldown(self, buff: str, slot: ActionType, cooldown_ticks: int, cast_end: int, params: dict[str, float]) -> None:
        # Until the buff is gone the cooldown can't start. Until it is applied, the bound is its full duration from the
        # cast's end; once applied it waits for the real end (apply_buff), which stack losses or a late apply can move.
        definition, buff_slot = self.buff_definition(buff)
        context = replace(self.formula_context(buff_slot), event_values=params)
        buff_end = self._buff_end(evaluate_formula(definition.duration, context), cast_end)
        self.pending_cooldowns[buff] = slot
        # Without a duration (Purge at rank 5) the cooldown waits until the buff is removed.
        self.cooldowns[slot] = math.inf if buff_end is None else buff_end + cooldown_ticks


    def take_effects(self, component_list: list[QueueComponent], tick: int) -> tuple[list[QueueComponent], list[EffectResult]]:
        self._remember_hp(tick)
        damages = []
        heals = []
        shields = []
        stati = []
        costs = []
        for component in component_list:
            match component.type_:
                case EffectType.DAMAGE:
                    damages.append(component)
                case EffectType.HEAL:
                    heals.append(component)
                case EffectType.SHIELD:
                    shields.append(component)
                case EffectType.STATUS:
                    stati.append(component)
                case EffectType.COST:
                    costs.append(component)
                case _:
                    pass
        self._apply_shields(shields, tick)
        vamps, results = self._apply_damages(damages, tick)
        results.extend(self._apply_heals(heals, tick))
        results.extend(self._apply_costs(costs))
        self._apply_status_effects(stati, tick)
        return vamps, results