"""A stage rule with `from_cast_start` counts its delay from the cast start; the lock and cooldown still follow the cast time."""
import pytest
from pydantic import ValidationError

from src.server.models.champion import Champion
from src.server.models.enums import ActionType, Actor, EffectType, to_ticks
from src.server.models.rule import Rule
from src.server.simulation.simulation import Simulation
from src.tests.test_lanes import blue, champion

CAST_TICKS = to_ticks(0.25)  # Annie Q


def from_cast_start(model: Champion) -> Champion:
    for rule in model.q.stages[0].rules:
        rule.from_cast_start = True
    return model


def annie_q_damage(sim: Simulation) -> list[int]:
    return [event.tick for event in sim.effect_list for result in event.result
            if result.source == ActionType.Q and result.type_ == EffectType.DAMAGE]


def run(load_champion, early: bool) -> tuple[Simulation, int]:
    annie = champion(load_champion, "annie", pyromania_start=0)
    if early:
        from_cast_start(annie.champion)
    sim = Simulation(annie, champion(load_champion, "darius"))
    sim.do_combo([blue(ActionType.Q)])
    return sim, annie.cooldowns[ActionType.Q]


def test_the_delay_counts_from_the_cast_start(load_champion):
    normal, _ = run(load_champion, early=False)
    early, _ = run(load_champion, early=True)

    assert annie_q_damage(early) == [tick - CAST_TICKS for tick in annie_q_damage(normal)]


def test_the_cooldown_still_starts_after_the_cast_time(load_champion):
    _, normal = run(load_champion, early=False)
    _, early = run(load_champion, early=True)

    assert early == normal


def test_the_caster_stays_locked_for_the_cast_time(load_champion):
    annie = champion(load_champion, "annie", pyromania_start=0)
    from_cast_start(annie.champion)
    sim = Simulation(annie, champion(load_champion, "darius"))

    sim.do_combo([blue(ActionType.Q), blue(ActionType.BA)])

    attack_starts = [event.tick for event in sim.effect_list for result in event.result
                     if result.actor == Actor.BLUE and result.source == ActionType.BA]
    assert min(attack_starts) > CAST_TICKS


def test_only_a_stage_rule_without_trigger_can_count_from_the_cast_start():
    with pytest.raises(ValidationError, match="from_cast_start"):
        Rule.parse_obj({"trigger": "on_hit", "from_cast_start": True})
