import pytest

from src.server.models.enums import TICK_SECONDS, ActionType, Actor, RuleActionType, Stat, Target, to_ticks
from src.server.models.request import Action, Rank
from src.server.models.rule import ApplyBuffAction, ApplyBuffProps, Rule
from src.server.simulation.character import Character
from src.server.simulation.events import RuleEvent
from src.server.simulation.simulation import Simulation


FINAL_HOUR_RANK_1_TICKS = to_ticks(8)


@pytest.fixture
def vayne(load_champion) -> Character:
    return Character(load_champion("vayne"), 6, Rank(q=3, w=1, e=1, r=1), [])

@pytest.fixture
def darius(load_champion) -> Character:
    return Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), [])


class TestBuffInstances():

    def test_buff_stats_count_while_active(self, vayne):
        base_ad = vayne.get_stat(Stat.AD)

        vayne.apply_buff("final_hour", vayne, 1, 0)

        assert vayne.get_stat(Stat.AD) == pytest.approx(base_ad + 35)


    def test_buff_ends_after_its_duration(self, vayne, darius):
        sim = Simulation(vayne, darius)

        sim.do_combo([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.R)])

        assert sim.tick == FINAL_HOUR_RANK_1_TICKS
        assert vayne.get_buff_stacks("final_hour") == 0


    def test_refresh_ignores_the_outdated_end(self, vayne):
        vayne.apply_buff("final_hour", vayne, 1, 0)
        vayne.apply_buff("final_hour", vayne, 1, 60)

        vayne.expire_buff("final_hour", FINAL_HOUR_RANK_1_TICKS)
        assert vayne.get_buff_stacks("final_hour") == 1

        vayne.expire_buff("final_hour", 60 + FINAL_HOUR_RANK_1_TICKS)
        assert vayne.get_buff_stacks("final_hour") == 0


    def test_elapsed_share_of_the_duration(self, vayne):
        assert vayne.get_buff_elapsed("final_hour") == 0
        vayne.apply_buff("final_hour", vayne, 1, 0)

        vayne.current_tick = FINAL_HOUR_RANK_1_TICKS // 4
        assert vayne.get_buff_elapsed("final_hour") == pytest.approx(0.25, abs=0.01)

        vayne.apply_buff("final_hour", vayne, 1, vayne.current_tick)
        assert vayne.get_buff_elapsed("final_hour") == 0


    def test_slowed_buff_elapses_slower(self, vayne):
        # What the simulation does when a slowing buff starts at tick 0 with rate 0.5.
        instance = vayne.apply_buff("final_hour", vayne, 1, 0)
        instance.end, instance.rate = 2 * FINAL_HOUR_RANK_1_TICKS, 0.5

        vayne.current_tick = FINAL_HOUR_RANK_1_TICKS
        assert vayne.get_buff_elapsed("final_hour") == pytest.approx(0.5)


    def test_elapsed_seconds_restart_on_a_refresh(self, vayne):
        # Annie E's speed decays with `elapsed`; a recast used to leave it decayed.
        instance = vayne.apply_buff("final_hour", vayne, 1, 0)
        vayne.current_tick = 60
        assert vayne.buff_elapsed(instance) == pytest.approx(60 * TICK_SECONDS)

        vayne.apply_buff("final_hour", vayne, 1, 60)
        assert vayne.buff_elapsed(instance) == 0
        vayne.current_tick = 90
        assert vayne.buff_elapsed(instance) == pytest.approx(30 * TICK_SECONDS)


    def test_elapsed_seconds_run_on_the_slowed_clock(self, vayne):
        instance = vayne.apply_buff("final_hour", vayne, 1, 0)
        instance.end, instance.rate = 2 * FINAL_HOUR_RANK_1_TICKS, 0.5

        vayne.current_tick = 60
        assert vayne.buff_elapsed(instance) == pytest.approx(30 * TICK_SECONDS)


    def test_elapsed_seconds_of_an_endless_buff(self, vayne):
        instance = vayne.apply_buff("final_hour", vayne, 1, 10)
        instance.end = None

        vayne.current_tick = 70
        assert vayne.buff_elapsed(instance) == pytest.approx(60 * TICK_SECONDS)


    def test_remaining_seconds(self, vayne):
        vayne.apply_buff("final_hour", vayne, 1, 0)
        vayne.current_tick = 30

        assert vayne.get_buff_remaining("final_hour") == pytest.approx((FINAL_HOUR_RANK_1_TICKS - 30) * TICK_SECONDS)
        assert vayne.get_buff_remaining("tumble") == 0
        vayne.active_buffs["final_hour"].end = None
        assert vayne.get_buff_remaining("final_hour") == float("inf")


    def test_an_application_can_set_its_own_duration(self, vayne, darius):
        # Sylas' passive: an attack starting with less than 0.5 s left refreshes it to 1 s, not to its full duration.
        vayne.apply_buff("final_hour", vayne, 1, 0)
        refresh = ApplyBuffAction(type_=RuleActionType.APPLY_BUFF,
                                  props=ApplyBuffProps(buff="final_hour", target=Target.SELF, stacks="0", duration="1"))
        event = RuleEvent(rule=Rule(actions=[refresh]), slot=ActionType.R, owner=Actor.BLUE, target=Actor.RED)

        Simulation(vayne, darius)._run_rule(event, 30)

        assert vayne.active_buffs["final_hour"].end == 30 + to_ticks(1)
        assert vayne.get_buff_stacks("final_hour") == 1


    def test_stacks_are_capped_at_max_stacks(self, vayne, darius):
        for _ in range(4):
            darius.apply_buff("silver_bolts", vayne, 1, 0)

        assert darius.get_buff_stacks("silver_bolts") == 3


    def test_stack_formulas_read_the_event_like_other_actions(self, vayne, darius):
        # e.g. "a stack per 100 damage dealt" in a damage-triggered rule
        apply = ApplyBuffAction(type_=RuleActionType.APPLY_BUFF,
                                props=ApplyBuffProps(buff="silver_bolts", target=Target.TARGET, stacks="floor(damage / 100)"))
        event = RuleEvent(rule=Rule(actions=[apply]), slot=ActionType.W, owner=Actor.BLUE, target=Actor.RED,
                          values={"damage": 250})

        Simulation(vayne, darius)._run_rule(event, 0)

        assert darius.get_buff_stacks("silver_bolts") == 2


    def test_removing_stacks_ends_the_buff_at_zero(self, vayne, darius):
        darius.apply_buff("silver_bolts", vayne, 3, 0)

        darius.remove_stacks("silver_bolts", 1, 0)
        assert darius.get_buff_stacks("silver_bolts") == 2

        darius.remove_stacks("silver_bolts", 2, 0)
        assert "silver_bolts" not in darius.active_buffs


    def test_buff_uses_the_rank_of_its_source(self, vayne, load_champion):
        vayne_rank_3 = Character(load_champion("vayne"), 16, Rank(q=5, w=5, e=5, r=3), [])

        vayne.apply_buff("final_hour", vayne_rank_3, 1, 0)

        assert vayne.active_buffs["final_hour"].end == to_ticks(12)
