import pytest
from pydantic import ValidationError

from src.server.models.enums import ActionType, to_ticks
from src.server.models.missile import Missile, missiles_named
from src.server.models.rule import ReturnFlight, Rule
from src.server.simulation.character import Character
from src.server.simulation.simulation import DEFAULT_DISTANCE, Simulation, hit_distance, return_distance
from src.tests.test_group_veigar import CAST_TICKS, VEIGAR_RADIUS, combo, darius, hits, veigar  # noqa: F401 (fixture)

DARIUS_RADIUS = 65


def q_rule(caster: Character) -> Rule:
    return next(rule for rule in caster.champion.q.stages[0].rules if rule.missile == "VeigarBalefulStrikeMis")


def fixed_speed(speed: float, width: float) -> Missile:
    return Missile(movement="FixedSpeedMovement", speed=speed, width=width)


def q_hit_tick(sim: Simulation) -> int:
    sim.do_combo(combo(ActionType.Q))
    [(tick, _)] = hits(sim, ActionType.Q)
    return tick


class TestGeometry():

    def test_distance_is_edge_to_edge_and_the_missile_hits_with_its_edge(self):
        # Centers at 550 + 65 + 65 = 680 (wiki: edge range 550 = centered range 680); the edge of a 100 wide
        # missile touches the target's hitbox 65 + 50 units before its center.
        assert hit_distance(550, 65, 100) == 680 - 65 - 50


    def test_a_targeted_missile_has_no_width(self):
        assert hit_distance(550, 65) == 615


    def test_a_missile_wider_than_the_gap_hits_at_once(self):
        assert hit_distance(0, 55, 200) == 0


    def test_the_return_hits_the_far_side_of_the_hitbox(self):
        # Turning at 900: the far side is at 680 + 65 (target radius) + 50 (half width).
        assert return_distance(550, 65, 65, 900, 100) == 900 - 795


    def test_a_target_reaching_past_the_turn_is_hit_as_the_missile_turns(self):
        assert return_distance(850, 65, 65, 900, 100) == 0


class TestFlight():

    def test_the_casters_radius_counts(self, load_champion, darius):
        caster = veigar(load_champion)
        caster.champion.gameplay_radius = 1000

        flight = hit_distance(DEFAULT_DISTANCE, 1000, 70) / 2200
        assert q_hit_tick(Simulation(caster, darius)) == CAST_TICKS + to_ticks(flight)


    def test_the_targets_radius_cancels_out(self, load_champion, darius):
        normal = q_hit_tick(Simulation(veigar(load_champion), darius))
        darius.champion.gameplay_radius = 1000

        assert q_hit_tick(Simulation(veigar(load_champion), darius)) == normal


    def test_a_returning_missile_hits_on_the_way_back(self, load_champion, darius):
        caster = veigar(load_champion)
        caster.champion.missiles |= {"Out": fixed_speed(1000, 100), "Back": fixed_speed(500, 100)}
        rule = q_rule(caster)
        rule.missile, rule.returning = "Out", ReturnFlight(missile="Back", turn_at="900")
        far_side = 100 + VEIGAR_RADIUS + 2 * DARIUS_RADIUS + 50

        tick = q_hit_tick(Simulation(caster, darius, distance=100))

        assert tick == CAST_TICKS + to_ticks(900 / 1000 + (900 - far_side) / 500)


class TestFormat():

    def test_returning_needs_the_outgoing_missile(self):
        with pytest.raises(ValidationError, match="needs the outgoing 'missile'"):
            Rule(returning={"missile": "AhriQReturnMissile", "turn_at": "900"})


    def test_both_missiles_are_named(self):
        # The patcher unvalidates an ability whose missile is gone, the data check warns about an unknown one.
        rule = Rule(missile="AhriQMissile", returning={"missile": "AhriQReturnMissile", "turn_at": "900"})

        assert missiles_named(rule) == {"AhriQMissile", "AhriQReturnMissile"}
