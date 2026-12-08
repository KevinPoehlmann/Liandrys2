from dataclasses import replace

import pytest

from src.server.models.enums import ActionType, Actor, Comparison, DamageSubType, EffectType, Stat, StatusType, Target, to_ticks
from src.server.models.request import Action, Rank
from src.server.models.rule import Buff, Condition, Input, Rule
from src.server.simulation.character import Character
from src.server.simulation.events import AttackLaunch, RuleEvent
from src.server.simulation.exceptions import ComboError
from src.server.simulation.simulation import Simulation
from src.tests.helpers import regenerated_health


class TestSimulation():

    def test_cast(self, sim: Simulation, action_effect_aa):
        sim._cast(Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.BA))
        # The clock stays at the start, only the attacker waits for the windup.
        assert (sim.tick, sim.lane_ticks) == (0, {Actor.BLUE: 7, Actor.RED: 0})
        assert list(sim.queue.keys())[0] == 7
        # The queued attack launches then and carries its cast instance (the first cast of the simulation).
        assert list(sim.queue.values())[0][0] == AttackLaunch(hit=replace(action_effect_aa.rule_events[0], cast=1))


    @pytest.mark.parametrize("blind_end, misses", [(8, True), (7, False)])
    def test_blind_counts_at_the_launch(self, sim: Simulation, blind_end, misses):
        # Blind lands during the windup: the attack misses; it ran out by the launch (tick 7): it hits.
        sim._cast(Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.BA))
        sim.actors[Actor.BLUE].status_effects[StatusType.BLIND] = [(blind_end, 0)]
        launch = next(entry for entry in sim.queue[7] if isinstance(entry, AttackLaunch))

        [hit] = sim._launch(launch, 7)

        assert (hit.rule.actions == []) == misses


    @pytest.mark.parametrize("input, output", [
        ([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.BA)], (55, 7, 1246.965)),
        ([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.BA), Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.BA)], (111, 41, 1191.67)),
    ])
    def test_do_combo(self, sim: Simulation, input, output):
        result = sim.do_combo(input)
        assert result.damage == output[0]
        assert result.ticks == output[1]
        assert round(sim.actors[Actor.RED].current_hp - regenerated_health(sim, Actor.RED), 3) == output[2]


class TestConditions():

    @pytest.mark.parametrize("key, holds", [("0.1 + 0.2", True), ("0.31", False)])
    def test_equal_ignores_float_noise(self, sim: Simulation, key, holds):
        condition = Condition(actor=Target.SELF, key=key, comparison=Comparison.EQ, value="0.3")
        event = RuleEvent(rule=Rule(actions=[]), slot=ActionType.BA, owner=Actor.BLUE, target=Actor.RED)

        assert sim._holds(condition, event) is holds


def vayne_with(load_champion, *, rules: list[dict], buffs: list[dict] = (), inputs: list[dict] = (), scenario=None) -> Character:
    champion = load_champion("vayne")
    champion.passive.rules += [Rule.parse_obj(rule) for rule in rules]
    champion.passive.buffs += [Buff.parse_obj(buff) for buff in buffs]
    champion.passive.inputs += [Input.parse_obj(declared) for declared in inputs]
    return Character(champion, 6, Rank(q=1, w=1, e=1, r=1), [], scenario=scenario)


def true_damage(amount: str) -> dict:
    return {"type_": "Damage", "props": {"target": "target", "amount": amount, "dmg_sub_type": "True"}}


def true_hits(sim: Simulation) -> list[tuple[int, float]]:
    return [(event.tick, result.value) for event in sim.effect_list for result in event.result
            if result.type_ == EffectType.DAMAGE and result.damage_sub_type == DamageSubType.TRUE]


class TestRulesRunInTheirTick():
    """Rules that run in the tick that triggers them still get their delay and their `for_each`."""

    def test_an_interval_rule_keeps_its_delay(self, load_champion):
        burning = {"name": "burning", "duration": "3", "interval": "1",
                   "rules": [{"trigger": "on_interval", "delay": "0.5", "actions": [true_damage("1")]}]}
        apply = {"trigger": "on_start", "actions": [{"type_": "ApplyBuff", "props": {"buff": "burning", "target": "target"}}]}
        sim = Simulation(vayne_with(load_champion, rules=[apply], buffs=[burning]),
                         Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        sim.do_combo([])

        assert true_hits(sim) == [(to_ticks(second) + to_ticks(0.5), 1) for second in (1, 2, 3)]


    @pytest.mark.parametrize("trigger", ["on_hit", "on_interval"])
    def test_a_rule_without_delay_runs_for_each_value(self, load_champion, trigger):
        marks = {"name": "marks", "default": [2, 3], "many": True}
        rule = {"trigger": trigger, "for_each": "marks", "actions": [true_damage("each")]}
        burning = {"name": "burning", "duration": "1", "interval": "1", "rules": [rule]}
        apply = {"trigger": "on_start", "actions": [{"type_": "ApplyBuff", "props": {"buff": "burning", "target": "target"}}]}
        rules, buffs = ([rule], []) if trigger == "on_hit" else ([apply], [burning])
        sim = Simulation(vayne_with(load_champion, rules=rules, buffs=buffs, inputs=[marks]),
                         Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        sim.do_combo([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.BA)])

        assert sorted(value for _, value in true_hits(sim)) == [2, 3]


class TestAttackTriggers():

    def test_on_hit_tells_an_abilitys_attack_from_a_basic_attack(self, load_champion):
        # Aphelios' Duskwave volley must not get main Infernum's basic attack bonus.
        attack = {"type_": "Attack", "props": {"target": "target", "amount": "ad"}}
        rules = [{"trigger": "on_start", "actions": [attack]},
                 {"trigger": "on_hit", "filter": {"source": ["ba"]}, "actions": [true_damage("1")]},
                 {"trigger": "on_hit", "filter": {"source": ["passive"]}, "actions": [true_damage("2")]}]
        sim = Simulation(vayne_with(load_champion, rules=rules), Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        sim.do_combo([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.BA)])

        assert sorted(value for _, value in true_hits(sim)) == [1, 2]


    def test_on_attack_start_fires_when_the_windup_starts(self, load_champion):
        rules = [{"trigger": "on_attack_start", "actions": [true_damage("1")]},
                 {"trigger": "on_attack", "actions": [true_damage("2")]}]
        sim = Simulation(vayne_with(load_champion, rules=rules), Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        sim.do_combo([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.BA)])

        (start, first), (launch, second) = true_hits(sim)
        assert (start, first, second) == (0, 1, 2)
        assert launch > start

    def test_an_attack_without_on_attack_still_applies_on_hit(self, load_champion):
        # Aphelios R's shots apply on-hit effects but no on-attack effects.
        attack = {"type_": "Attack", "props": {"target": "target", "amount": "ad", "on_attack": False}}
        rules = [{"trigger": "on_start", "actions": [attack]},
                 {"trigger": "on_attack_start", "actions": [true_damage("1")]},
                 {"trigger": "on_attack", "actions": [true_damage("2")]},
                 {"trigger": "on_hit", "actions": [true_damage("3")]}]
        sim = Simulation(vayne_with(load_champion, rules=rules), Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        sim.do_combo([])

        assert [value for _, value in true_hits(sim)] == [3]


    def test_the_on_hit_factor_scales_on_attack_start_too(self, load_champion):
        # Urgot's Purge: its shots deal 50 % on-hit and on-attack damage, the windup's start included.
        attack = {"type_": "Attack", "props": {"target": "target", "amount": "ad", "on_hit_factor": "0.5"}}
        rules = [{"trigger": "on_start", "actions": [attack]},
                 {"trigger": "on_attack_start", "actions": [true_damage("2")]}]
        sim = Simulation(vayne_with(load_champion, rules=rules), Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        sim.do_combo([])

        assert [value for _, value in true_hits(sim)] == [1]


def vayne_with_q_condition(load_champion) -> Character:
    """Vayne's attacks mark the target on hit; Q may only start against a marked target (Gravitum Q's slow)."""
    champion = load_champion("vayne")
    champion.passive.buffs.append(Buff(name="marked"))
    champion.passive.rules.append(Rule.parse_obj({"trigger": "on_hit", "actions": [
        {"type_": "ApplyBuff", "props": {"buff": "marked", "target": "target"}}, true_damage("1")]}))
    stage = champion.q.stages[0]
    stage.conditions = [Condition(actor=Target.TARGET, key="stacks_marked", comparison=Comparison.GE, value="1")]
    stage.rules.append(Rule.parse_obj({"actions": [true_damage("2")]}))
    return Character(champion, 6, Rank(q=1, w=1, e=1, r=1), [])


class TestStageConditions():

    def test_the_cast_waits_until_the_condition_holds(self, load_champion):
        sim = Simulation(vayne_with_q_condition(load_champion), Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        # Q comes right after the windup, but waits until the attack's missile has landed and marked the target.
        sim.do_combo([Action(actor=Actor.BLUE, target=Actor.RED, action_type=action) for action in (ActionType.BA, ActionType.Q)])

        (hit, _), (q_cast, _) = true_hits(sim)
        assert q_cast == hit


    def test_a_condition_that_never_holds_is_a_combo_error(self, load_champion):
        sim = Simulation(vayne_with_q_condition(load_champion), Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        with pytest.raises(ComboError, match="stage conditions never hold"):
            sim.do_combo([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.Q)])


    def test_a_condition_that_holds_only_past_the_wait_limit_says_so(self, load_champion):
        vayne = vayne_with_q_condition(load_champion)
        vayne.passive.rules.append(Rule.parse_obj({"trigger": "on_start", "delay": "700", "actions": [
            {"type_": "ApplyBuff", "props": {"buff": "marked", "target": "target"}}]}))
        sim = Simulation(vayne, Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        with pytest.raises(ComboError, match="would wait more than 600 s for its stage conditions"):
            sim.do_combo([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.Q)])


    def test_a_condition_sees_the_casts_parameters(self, load_champion):
        champion = load_champion("vayne")
        champion.q.inputs.append(Input(name="charge", per_cast=True))
        champion.q.stages[0].conditions = [Condition(actor=Target.SELF, key="charge", comparison=Comparison.GE, value="1")]
        champion.q.stages[0].rules.append(Rule.parse_obj({"actions": [true_damage("2")]}))
        sim = Simulation(Character(champion, 6, Rank(q=1, w=1, e=1, r=1), []),
                         Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        sim.do_combo([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.Q, params={"charge": 2})])

        assert [value for _, value in true_hits(sim)] == [2]


    def test_a_failed_recast_starts_over_once_its_window_closes(self, load_champion):
        # Lee Sin: Q1 was blocked, so no mark; the next Q can't be Q2 and waits for the window's end to be Q1 again.
        champion = load_champion("vayne")
        first = champion.q.stages[0].copy(update={"rules": [Rule.parse_obj({"actions": [true_damage("1")]})]})
        recast = first.copy(update={"recast_window": "3", "rules": [Rule.parse_obj({"actions": [true_damage("2")]})],
                                    "conditions": [Condition(actor=Target.TARGET, key="stacks_marked", comparison=Comparison.GE, value="1")]})
        champion.q.stages = [first, recast]
        champion.passive.buffs.append(Buff(name="marked"))
        sim = Simulation(Character(champion, 6, Rank(q=1, w=1, e=1, r=1), []),
                         Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        sim.do_combo([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.Q)] * 2)

        (_, first_value), (second_tick, second_value) = true_hits(sim)
        assert (first_value, second_value) == (1, 1)
        assert second_tick > to_ticks(3)


    def test_a_condition_reads_the_state_at_the_tick_the_stage_starts(self, load_champion):
        # Nothing is queued until the buff ends after 3 s, yet the condition holds at the delayed cast's tick (1.5 s).
        champion = load_champion("vayne")
        champion.passive.buffs.append(Buff(name="charge", duration="3"))
        champion.passive.rules.append(Rule.parse_obj({"trigger": "on_start", "actions": [
            {"type_": "ApplyBuff", "props": {"buff": "charge", "target": "self"}}]}))
        champion.q.stages[0].conditions = [Condition(actor=Target.SELF, key="remaining_charge", comparison=Comparison.LE, value="2")]
        champion.q.stages[0].rules.append(Rule.parse_obj({"actions": [true_damage("2")]}))
        sim = Simulation(Character(champion, 6, Rank(q=1, w=1, e=1, r=1), []),
                         Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        sim.do_combo([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.Q, delay=1.5)])

        [(tick, _)] = true_hits(sim)
        assert to_ticks(1.5) <= tick < to_ticks(3)


    def test_a_pet_condition_without_a_pet_does_not_hold(self, load_champion):
        # "Tibbers is alive" after Tibbers expired: the key waits like any other condition, it isn't a data error.
        champion = load_champion("vayne")
        champion.q.stages[0].conditions = [Condition(actor=Target.PET, key="1", comparison=Comparison.EQ, value="1")]
        sim = Simulation(Character(champion, 6, Rank(q=1, w=1, e=1, r=1), []),
                         Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        with pytest.raises(ComboError, match="stage conditions never hold"):
            sim.do_combo([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.Q)])


class TestAttackTimer():
    """Tristana Q in the practice tool: attack speed lost mid-timer stretches it, attack speed gained waits."""

    RAPID_FIRE = {"name": "rapid_fire", "stats": [{"stat": "attackspeed", "formula": "1"}]}
    ATTACK_STARTS = {"trigger": "on_attack_start", "actions": [true_damage("1")]}

    def second_attack_start(self, load_champion, apply_rule: dict, duration: str) -> int:
        rules = [apply_rule, self.ATTACK_STARTS]
        vayne = vayne_with(load_champion, rules=rules, buffs=[self.RAPID_FIRE | {"duration": duration}])
        sim = Simulation(vayne, Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))
        sim.do_combo([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.BA)] * 2)
        return true_hits(sim)[1][0]

    @staticmethod
    def slow_attack_ticks(load_champion) -> int:
        return to_ticks(1 / vayne_with(load_champion, rules=[]).get_stat(Stat.ATTACKSPEED_P))

    def test_attack_speed_gained_mid_timer_waits_for_the_next_attack(self, load_champion):
        apply = {"trigger": "on_start", "delay": "0.2",
                 "actions": [{"type_": "ApplyBuff", "props": {"buff": "rapid_fire", "target": "self"}}]}

        assert self.second_attack_start(load_champion, apply, "7") == self.slow_attack_ticks(load_champion)

    def test_attack_speed_lost_mid_timer_stretches_it_to_a_full_slow_attack(self, load_champion):
        apply = {"trigger": "on_start", "actions": [{"type_": "ApplyBuff", "props": {"buff": "rapid_fire", "target": "self"}}]}

        assert self.second_attack_start(load_champion, apply, "0.3") == self.slow_attack_ticks(load_champion)


class TestHealthBeforeTheHit():

    def test_every_damage_of_a_tick_sees_the_health_before_the_tick(self, load_champion):
        # Dark Harvest's 50 %: two parts landing together trigger on neither if the first alone crosses the threshold.
        rules = [{"trigger": "on_start", "actions": [true_damage("100"), true_damage("200")]},
                 {"trigger": "on_damage_dealt",
                  "conditions": [{"actor": "self", "key": "damage", "comparison": "Greater than", "value": "50"},
                                 {"actor": "self", "key": "target_hp_before_hit", "comparison": "Equal",
                                  "value": "target_max_hp"}],
                  "actions": [true_damage("1")]}]
        sim = Simulation(vayne_with(load_champion, rules=rules), Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))

        sim.do_combo([])

        assert sorted(value for _, value in true_hits(sim)) == [1, 1, 100, 200]


    def test_a_later_tick_sees_the_current_health(self, load_champion):
        darius = Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), [])
        darius.take_effects([], 3)
        darius.current_hp -= 100
        darius.current_tick = 3
        assert darius.hp_before_hit == darius.max_hp

        darius.current_tick = 4
        assert darius.hp_before_hit == darius.max_hp - 100
