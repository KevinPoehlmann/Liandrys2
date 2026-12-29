import math

import pytest
from pydantic import ValidationError

from src.server.models.champion import Champion
from src.server.models.enums import TICK_SECONDS, ActionType, Actor, EffectType, Stat, StatMode, stat_growth, to_ticks
from src.server.models.request import Action, Rank
from src.server.models.rule import Buff, Input, Rule, SlowedWhile, StatModifier
from src.server.simulation.character import Character, ShieldInstance
from src.server.simulation.components import ProcessedShieldProperties, QueueComponent
from src.server.simulation.events import BuffEnd, RuleEvent
from src.server.simulation.exceptions import ComboError, DataError
from src.server.simulation.formula import FormulaContext, evaluate_formula
from src.server.simulation.simulation import Simulation


def vayne_with(champion: Champion, *buffs: Buff, scenario: dict | None = None) -> Character:
    champion.passive.buffs += buffs
    return Character(champion, 6, Rank(q=1, w=1, e=1, r=1), [], scenario)


def modifiers(*stats: StatModifier) -> Buff:
    return Buff(name="modifier", stats=list(stats))


class TestPercentModifiers():

    def bonus_attackspeed(self, load_champion, *stats: StatModifier) -> float:
        vayne = vayne_with(load_champion("vayne"), modifiers(*stats))
        vayne.apply_buff("modifier", vayne, 1, 0)
        return vayne.get_stat(Stat.BONUS_ATTACKSPEED_P)

    def test_it_scales_the_whole_bonus_buffs_included(self, load_champion):
        # Fishbones: 10 % less of all bonus attack speed, the level growth and other buffs too.
        growth = self.bonus_attackspeed(load_champion)
        buffed = self.bonus_attackspeed(load_champion, StatModifier(stat=Stat.ATTACKSPEED_P, formula="0.3"),
                                        StatModifier(stat=Stat.ATTACKSPEED_P, formula="-0.1", mode=StatMode.PERCENT))
        assert growth > 0
        assert buffed == pytest.approx((growth + 0.3) * 0.9)

    def test_percents_add_up(self, load_champion):
        growth = self.bonus_attackspeed(load_champion)
        percent = StatModifier(stat=Stat.ATTACKSPEED_P, formula="-0.1", mode=StatMode.PERCENT)
        assert self.bonus_attackspeed(load_champion, percent, percent) == pytest.approx(growth * 0.8)

    def test_total_attack_speed_uses_the_scaled_bonus(self, load_champion):
        vayne = vayne_with(load_champion("vayne"), modifiers(
            StatModifier(stat=Stat.ATTACKSPEED_P, formula="-0.5", mode=StatMode.PERCENT)))
        growth = vayne.get_stat(Stat.BONUS_ATTACKSPEED_P)
        vayne.apply_buff("modifier", vayne, 1, 0)
        champion = vayne.champion
        assert vayne.get_stat(Stat.ATTACKSPEED_P) == pytest.approx(
            champion.attackspeed + champion.attackspeed_ratio * growth * 0.5)

    def test_on_a_multiplying_stat_it_is_a_data_error(self, load_champion):
        vayne = vayne_with(load_champion("vayne"), modifiers(
            StatModifier(stat=Stat.ARMOR_PEN_P, formula="0.1", mode=StatMode.PERCENT)))
        vayne.apply_buff("modifier", vayne, 1, 0)
        with pytest.raises(DataError, match="already stacks by multiplying"):
            vayne.get_stat(Stat.ARMOR_PEN_P)


def test_base_attackspeed_leaves_out_the_growth(load_champion):
    # Aphelios' sentry attacks at his base attack speed plus part of his bonus.
    vayne = vayne_with(load_champion("vayne"))
    context = FormulaContext(source=vayne)
    assert evaluate_formula("base_attackspeed", context) == vayne.champion.attackspeed
    assert evaluate_formula("attackspeed", context) == pytest.approx(
        vayne.champion.attackspeed + vayne.champion.attackspeed_ratio * evaluate_formula("bonus_attackspeed", context))


def test_item_growth_attackspeed_leaves_out_buffs(load_champion, load_item):
    # Garen E's spins count only item stats and level growth.
    champion = load_champion("vayne")
    champion.passive.buffs.append(modifiers(StatModifier(stat=Stat.ATTACKSPEED_P, formula="0.3")))
    item = load_item("sheen")
    item.stats[Stat.ATTACKSPEED_P] = 0.1
    vayne = Character(champion, 6, Rank(q=1, w=1, e=1, r=1), [item])
    vayne.apply_buff("modifier", vayne, 1, 0)
    context = FormulaContext(source=vayne)
    growth = vayne.champion.attackspeed_per_lvl * stat_growth(6)
    assert evaluate_formula("item_growth_attackspeed", context) == pytest.approx(growth + 0.1)
    assert evaluate_formula("bonus_attackspeed", context) == pytest.approx(growth + 0.4)


REVD_UP = Buff(name="revd_up", duration="2.5", max_stacks=3, stack_decay="1")
STEP = 32  # 1 s, rounded up to whole buff updates of 8 ticks (31 ticks -> 32)


class TestStackDecay():

    def test_each_end_takes_one_stack_and_starts_the_next_step(self, load_champion):
        vayne = vayne_with(load_champion("vayne"), REVD_UP.copy())
        end = vayne.apply_buff("revd_up", vayne, 3, 0).end

        next_end = vayne.expire_buff("revd_up", end)
        assert (vayne.get_buff_stacks("revd_up"), next_end) == (2, end + STEP)
        assert vayne.get_buff_elapsed("revd_up") == 0  # the step is the buff's duration now

        vayne.expire_buff("revd_up", next_end)
        assert vayne.expire_buff("revd_up", next_end + STEP) is None
        assert "revd_up" not in vayne.active_buffs

    @pytest.mark.parametrize("step, ticks", [("2.5", 80), ("0.264", 8), ("0", 0)])
    def test_steps_last_whole_buff_updates(self, load_champion, step, ticks):
        # Rev'd up: a stack falls on a buff update and the next step counts from there, 2.5 s become 2.64 s.
        vayne = vayne_with(load_champion("vayne"), REVD_UP.copy(update={"stack_decay": step}))
        end = vayne.apply_buff("revd_up", vayne, 3, 0).end
        assert vayne.expire_buff("revd_up", end) == end + ticks

    def test_a_refresh_still_makes_the_old_end_outdated(self, load_champion):
        vayne = vayne_with(load_champion("vayne"), REVD_UP.copy())
        end = vayne.apply_buff("revd_up", vayne, 3, 0).end
        vayne.apply_buff("revd_up", vayne, 1, 30)

        assert vayne.expire_buff("revd_up", end) is None
        assert vayne.get_buff_stacks("revd_up") == 3

    def test_the_simulation_schedules_the_next_step(self, load_champion):
        vayne = vayne_with(load_champion("vayne"), REVD_UP.copy())
        sim = Simulation(vayne, Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))
        end = vayne.apply_buff("revd_up", vayne, 2, 0).end
        sim.queue[end] = [BuffEnd(bearer=Actor.BLUE, buff="revd_up", end=end)]

        sim._run_tick(end)

        assert vayne.get_buff_stacks("revd_up") == 1
        assert sim.queue[end + STEP] == [BuffEnd(bearer=Actor.BLUE, buff="revd_up", end=end + STEP)]

    @pytest.mark.parametrize("duration, tick_on_end, ticks", [
        # Ends at 91, 123 and 155: the stacks left keep the rhythm after the first loss.
        ("3", False, [31, 61, 91, 122, 152]),
        # Ends at 76, 108 and 140: no extra tick at a decaying end, only at the last one.
        ("2.5", True, [31, 61, 91, 122, 140]),
    ])
    def test_an_interval_ticks_until_the_last_stack_falls(self, load_champion, duration, tick_on_end, ticks):
        ticking = REVD_UP.copy(update={"duration": duration, "interval": "1", "tick_on_end": tick_on_end})
        vayne = vayne_with(load_champion("vayne"), ticking)
        sim = Simulation(vayne, Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))
        instance = vayne.apply_buff("revd_up", vayne, 3, 0)
        sim.queue.setdefault(instance.end, []).append(BuffEnd(bearer=Actor.BLUE, buff="revd_up", end=instance.end))
        sim._schedule_interval(Actor.BLUE, instance)

        assert interval_ticks(sim) == ticks
        assert "revd_up" not in vayne.active_buffs

    def test_a_new_stack_takes_the_tick_at_the_end_back(self, load_champion):
        # The end at 76 would have ticked for the last stack; with a second one it only decays, the rhythm goes on.
        ticking = REVD_UP.copy(update={"duration": "2.5", "interval": "1", "tick_on_end": True, "refresh": False})
        vayne = vayne_with(load_champion("vayne"), ticking)
        sim = Simulation(vayne, Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))
        instance = vayne.apply_buff("revd_up", vayne, 1, 0)
        sim.queue.setdefault(instance.end, []).append(BuffEnd(bearer=Actor.BLUE, buff="revd_up", end=instance.end))
        sim._schedule_interval(Actor.BLUE, instance)
        add_stack = Rule.parse_obj({"actions": [{"type_": "ApplyBuff", "props": {"buff": "revd_up", "target": "self"}}]})
        sim.queue[70] = [RuleEvent(rule=add_stack, slot=ActionType.PASSIVE, owner=Actor.BLUE, target=Actor.RED)]

        assert interval_ticks(sim) == [31, 61, 91, 108]

    def test_a_decay_to_an_endless_buff_keeps_ticking(self, load_champion):
        endless = REVD_UP.copy(update={"interval": "1", "stack_decay": "inf"})
        vayne = vayne_with(load_champion("vayne"), endless)
        sim = Simulation(vayne, Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))
        instance = vayne.apply_buff("revd_up", vayne, 2, 0)
        sim.queue.setdefault(instance.end, []).append(BuffEnd(bearer=Actor.BLUE, buff="revd_up", end=instance.end))
        sim._schedule_interval(Actor.BLUE, instance)

        assert interval_ticks(sim, until=200) == [31, 61, 91, 122, 152, 182]

    def test_a_slowed_decay_keeps_the_tick_before_its_stretched_end(self, load_champion):
        # Ends at 152 (2.5 s at half speed); the next step ends at 184, stretched to 216, so the tick at 200 still comes.
        slowed = REVD_UP.copy(update={"interval": "2.2", "slowed_while": [SlowedWhile(buff="pool", rate=0.5)]})
        vayne = vayne_with(load_champion("vayne"), slowed, Buff(name="pool"))
        sim = Simulation(vayne, Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))
        vayne.apply_buff("pool", vayne, 1, 0)
        instance = vayne.apply_buff("revd_up", vayne, 2, 0)
        sim._rescale_slowed_buffs(Actor.BLUE, 0)
        sim._schedule_interval(Actor.BLUE, instance)

        assert interval_ticks(sim) == [67, 134, 200]
        assert "revd_up" not in vayne.active_buffs

    def test_a_snapshot_follows_the_stacks_lost(self, load_champion):
        snapshot = StatModifier(stat=Stat.AD, formula="10 * stacks", snapshot=True)
        vayne = vayne_with(load_champion("vayne"), REVD_UP.copy(update={"stats": [snapshot]}))
        instance = vayne.apply_buff("revd_up", vayne, 3, 0)
        assert instance.snapshots == {0: 30}

        vayne.expire_buff("revd_up", instance.end)
        assert instance.snapshots == {0: pytest.approx(20)}
        vayne.remove_stacks("revd_up", 1, instance.end)
        assert instance.snapshots == {0: pytest.approx(10)}

    def test_the_step_sees_the_applying_casts_parameters(self, load_champion):
        charged = REVD_UP.copy(update={"stack_decay": "charge"})
        vayne = vayne_with(load_champion("vayne"), charged)
        end = vayne.apply_buff("revd_up", vayne, 3, 0, values={"charge": 2.0}).end
        assert vayne.expire_buff("revd_up", end) == end + 64  # 2 s = 61 ticks, rounded up to 8 updates

    def test_remaining_and_blocks_last_until_the_last_stack(self, load_champion):
        blocking = REVD_UP.copy(update={"blocks": [ActionType.Q]})
        vayne = vayne_with(load_champion("vayne"), blocking)
        end = vayne.apply_buff("revd_up", vayne, 3, 0).end
        last = end + 2 * STEP

        assert vayne.get_buff_remaining("revd_up") == pytest.approx(last * TICK_SECONDS)
        assert vayne._action_delay(ActionType.Q, 0) == last

    def test_a_deferred_cooldown_waits_for_the_applied_buff(self, load_champion):
        # Its stack losses move the end past the estimate from the cast, so the removal decides.
        vayne = vayne_with(load_champion("vayne"), REVD_UP.copy())
        vayne._defer_cooldown("revd_up", ActionType.Q, 30, 10, {})
        assert vayne.cooldowns[ActionType.Q] == 10 + to_ticks(2.5) + 30

        instance = vayne.apply_buff("revd_up", vayne, 3, 10)
        assert vayne.cooldowns[ActionType.Q] == float("inf")
        vayne.remove_buff("revd_up", instance.end + STEP)
        assert vayne.cooldowns[ActionType.Q] == instance.end + STEP + vayne._cooldown_ticks(ActionType.Q)

    def test_the_cooldown_estimate_sees_the_casts_parameters(self, load_champion):
        vayne = vayne_with(load_champion("vayne"), REVD_UP.copy(update={"duration": "charge"}))
        vayne._defer_cooldown("revd_up", ActionType.Q, 30, 10, {"charge": 2.0})
        assert vayne.cooldowns[ActionType.Q] == 10 + to_ticks(2) + 30


def interval_ticks(sim: Simulation, until: float = math.inf) -> list[int]:
    """Runs the queue (up to `until`) and returns the ticks the buff's interval fired at."""
    ticks, run = [], sim._interval_events

    def recording(buff_tick):
        instance = sim.actors[buff_tick.bearer].active_buffs.get(buff_tick.buff)
        if instance is not None and instance.next_interval == buff_tick.tick:
            ticks.append(buff_tick.tick)
        return run(buff_tick)

    sim._interval_events = recording
    while sim.queue and min(sim.queue) <= until:
        sim._run_tick(min(sim.queue))
    return ticks


def shield(value: float, duration: int, stack: bool = False, cap: float = float("inf"),
           source: ActionType = ActionType.W) -> QueueComponent:
    props = ProcessedShieldProperties(value=value, duration=duration, stack=stack, cap=cap)
    return QueueComponent(source=source, actor=Actor.BLUE, target=Actor.BLUE, type_=EffectType.SHIELD, props=props)


class TestStackingShields():

    @pytest.fixture
    def lux(self, load_champion) -> Character:
        lux = vayne_with(load_champion("vayne"))
        lux.shields = [ShieldInstance(60, 30, ActionType.W, Actor.BLUE, None), ShieldInstance(90, 40, ActionType.Q, Actor.BLUE, None)]
        return lux

    def test_it_adds_onto_the_slots_shield_with_the_new_duration(self, lux):
        # Lux W's return: what is left of the first shield plus the second, for the full duration again.
        lux._apply_shields([shield(50, 75, stack=True)], 30)
        assert lux.shields == [ShieldInstance(90, 40, ActionType.Q, Actor.BLUE, None),
                               ShieldInstance(105, 80, ActionType.W, Actor.BLUE, None)]

    def test_a_shield_without_stack_stays_separate(self, lux):
        lux._apply_shields([shield(50, 75)], 30)
        assert len(lux.shields) == 3

    def test_the_cap_holds_for_the_stacked_total(self, lux):
        # Severum's overheal: every heal adds to one shield of at most MaxShield.
        lux._apply_shields([shield(50, 75, stack=True, cap=60)], 30)
        assert lux.shields[-1].value == 60

    def test_a_used_up_shield_isnt_stacked_onto(self, lux):
        lux.shields[0] = ShieldInstance(60, 0, ActionType.W, Actor.BLUE, None)
        lux._apply_shields([shield(50, 75, stack=True)], 30)
        assert lux.shields[-1] == ShieldInstance(105, 50, ActionType.W, Actor.BLUE, None)


class TestInputBounds():

    def vladimir(self, load_champion, bound: str) -> Champion:
        champion = load_champion("vladimir")
        champion.passive.inputs[0].max = bound
        return champion

    def test_a_bound_is_a_formula(self, load_champion):
        # Jinx E: the step-in time lies between the chompers' arming and their end, both named values.
        with pytest.raises(ComboError, match="between 0 and 0.666667, got 1"):
            Character(self.vladimir(load_champion, "level / 9"), 6, Rank(q=1, w=1, e=1, r=1), [], {"crimson_rush_start": 1})
        Character(self.vladimir(load_champion, "level / 9"), 9, Rank(q=1, w=1, e=1, r=1), [], {"crimson_rush_start": 1})

    def test_no_bound_is_unbounded(self, load_champion):
        champion = load_champion("vladimir")
        champion.passive.inputs[0] = Input(name="crimson_rush_start")
        Character(champion, 6, Rank(q=1, w=1, e=1, r=1), [], {"crimson_rush_start": -5})

    def test_a_per_cast_bound_reads_its_ability(self, load_champion):
        champion = load_champion("vayne")
        champion.q.inputs = [Input(name="distance", per_cast=True, max="by_rank(1, 2, 3, 4, 5)")]
        vayne = Character(champion, 6, Rank(q=2, w=1, e=1, r=1), [])
        with pytest.raises(ComboError, match="between -inf and 2"):
            vayne._cast_params(champion.q, Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.Q,
                                                  params={"distance": 3}))

    @pytest.mark.parametrize("value", [2, 0.5, -1])
    def test_a_choice_is_an_index(self, load_champion, value):
        champion = load_champion("vladimir")
        champion.passive.inputs[0] = Input(name="start_form", choices=["Human", "Cougar"])
        with pytest.raises(ComboError, match=r"one of \['Human', 'Cougar'\] \(0 to 1\)"):
            Character(champion, 6, Rank(q=1, w=1, e=1, r=1), [], {"start_form": value})
        Character(champion, 6, Rank(q=1, w=1, e=1, r=1), [], {"start_form": 1})

    @pytest.mark.parametrize("fields, problem", [
        ({"choices": ["Human"]}, "at least two"),
        ({"choices": ["Human", "Cougar"], "max": "1"}, "no min or max"),
        ({"choices": ["Human", "Cougar"], "default": 2}, "no index"),
        ({"choices": ["Human", "Cougar"], "many": True, "default": [0, 1.5]}, "no index"),
    ])
    def test_choices_replace_the_bounds(self, fields, problem):
        with pytest.raises(ValidationError, match=problem):
            Input(name="start_form", **fields)

    def test_the_shape_fails_before_the_setup_reads_the_input(self, load_champion):
        champion = load_champion("vayne")
        champion.passive.inputs.append(Input(name="feast_stacks"))
        champion.passive.stats.append(StatModifier(stat=Stat.HP, formula="feast_stacks * 80"))
        with pytest.raises(ComboError, match="takes one value"):
            Character(champion, 6, Rank(q=1, w=1, e=1, r=1), [], {"feast_stacks": [1, 2]})


class TestModifyCooldown():

    def test_an_empty_summoner_or_item_slot_is_left_alone(self, load_champion):
        vayne = vayne_with(load_champion("vayne"))
        vayne.modify_cooldown(ActionType.S1, 0, 5, False, None)
        vayne.modify_cooldown(ActionType.I1, 0, 5, False, None)
        assert ActionType.S1 not in vayne.cooldowns and ActionType.I1 not in vayne.cooldowns

    def test_a_slot_without_cooldown_is_a_data_error(self, load_champion):
        # A rune or passive rule without `slot` would modify its own slot, which has no cooldown.
        vayne = vayne_with(load_champion("vayne"))
        with pytest.raises(DataError, match="RUNE1 has no cooldown"):
            vayne.modify_cooldown(ActionType.RUNE1, 0, 5, False, None)


def test_a_debuffs_conversion_ignores_its_sources_conversions(load_champion):
    # The debuff reads its source's AD; the source's own conversion (+100 AD) must not feed it.
    enemy_champion = load_champion("darius")
    enemy_champion.passive.stats.append(StatModifier(stat=Stat.AD, formula="100", conversion=True))
    enemy_champion.passive.buffs.append(Buff(name="sunder", stats=[StatModifier(stat=Stat.ARMOR, formula="ad", conversion=True)]))
    enemy = Character(enemy_champion, 6, Rank(q=1, w=1, e=1, r=1), [])
    vayne = vayne_with(load_champion("vayne"))
    armor = vayne.get_stat(Stat.ARMOR)

    vayne.apply_buff("sunder", enemy, 1, 0)

    assert vayne.get_stat(Stat.ARMOR) - armor == pytest.approx(enemy.get_stat(Stat.AD) - 100)
