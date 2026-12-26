import pytest

from src.server.models.enums import ActionType, Actor, EffectType, Stat
from src.server.models.request import Action, DummySetup, Rank
from src.server.simulation.character import Character
from src.server.simulation.simulation import Simulation
from src.server.simulation.target_dummy import DummyCharacter, target_dummy
from src.tests.test_lanes import blue


def fight_against_a_dummy(load_champion, health: float):
    dummy_champion = target_dummy(DummySetup())
    dummy_champion.hp = health
    dummy = DummyCharacter(dummy_champion, 1, Rank(q=0, w=0, e=0, r=0), [])
    annie = Character(load_champion("annie"), 6, Rank(q=1, w=1, e=1, r=1), [])
    return dummy, Simulation(annie, dummy).do_combo([blue(ActionType.Q)])


def test_its_health_stops_at_1_but_the_damage_counts_in_full(load_champion):
    dummy, response = fight_against_a_dummy(load_champion, health=10)

    hits = [result.value for event in response.effect_list for result in event.result
            if result.type_ == EffectType.DAMAGE and result.target == Actor.RED]
    assert hits and hits[0] > 10
    assert dummy.current_hp == 1
    assert Actor.RED not in response.deaths


def test_an_execute_takes_it_to_1_and_stops(load_champion, load_item):
    dummy = DummyCharacter(target_dummy(DummySetup()), 1, Rank(q=0, w=0, e=0, r=0), [])
    annie = Character(load_champion("annie"), 1, Rank(q=0, w=0, e=0, r=0), [load_item("the_collector")])
    dummy.current_hp = annie.get_stat(Stat.AD) + 30
    attack = Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.BA, crit=False)

    response = Simulation(annie, dummy).do_combo([attack, attack])

    executes = [result.value for event in response.effect_list for result in event.result
                if result.origin and result.origin.name == "The Collector" and result.value > 0]
    assert executes == [pytest.approx(29)]
    assert dummy.current_hp == 1
    assert Actor.RED not in response.deaths
