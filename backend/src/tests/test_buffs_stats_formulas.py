import pytest

from src.server.models.champion import Champion
from src.server.models.enums import ActionType, Actor, EffectType, Stat, StatMode, to_ticks
from src.server.models.request import Action, Rank
from src.server.models.rule import Buff, Input, StatModifier
from src.server.simulation.character import Character, ShieldInstance
from src.server.simulation.components import ProcessedShieldProperties, QueueComponent
from src.server.simulation.events import BuffEnd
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
