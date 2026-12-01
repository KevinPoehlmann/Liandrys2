from dataclasses import replace

import pytest

from src.server.models.enums import ActionType, Actor, Comparison, DamageSubType, EffectType, Target, to_ticks
from src.server.models.request import Action, Rank
from src.server.models.rule import Buff, Condition, Input, Rule
from src.server.simulation.character import Character
from src.server.simulation.events import RuleEvent
from src.server.simulation.simulation import Simulation
from src.tests.helpers import regenerated_health


class TestSimulation():

    def test_cast(self, sim: Simulation, action_effect_aa):
        sim._cast(Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.BA))
        assert sim.tick == 7
        assert list(sim.queue.keys())[0] == 7
        # The queued attack carries its cast instance (the first cast of the simulation).
        assert list(sim.queue.values())[0][0] == replace(action_effect_aa.rule_events[0], cast=1)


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
