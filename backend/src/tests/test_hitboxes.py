import pytest
from pydantic import ValidationError

from src.server.models.enums import ActionType, to_ticks
from src.server.models.missile import Missile, missiles_named
from src.server.models.rule import ReturnFlight, Rule
from src.server.simulation.character import Character
from src.server.simulation.formula import evaluate_formula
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

    def test_distance_is_edge_to_edge_and_the_missile_center_touches_the_hitbox(self):
        # Centers at 550 + 65 + 80 = 695 (wiki: edge range 550 = centered 680 between two radius 65 champions); the
        # missile's center touches the target's hitbox 80 units before its center, whatever the missile's width.
        assert hit_distance(550, 65) == 695 - 80


    def test_the_return_hits_the_far_side_of_the_hitbox(self):
        # Ahri Q against Cho'Gath (radius 80) at attack range: measured back at ~750 units, far side at 695 + 80.
        assert return_distance(550, 65, 80, 900) == 900 - 775


    def test_a_target_reaching_past_the_turn_is_hit_as_the_missile_turns(self):
        assert return_distance(850, 65, 65, 900) == 0


class TestFormulaDistances():

    CENTERS = 300 + VEIGAR_RADIUS + DARIUS_RADIUS

    @pytest.mark.parametrize("name, veigars, darius_", [("distance", 300, 300), ("center_distance", CENTERS, CENTERS),
                                                        ("flight_distance", 300 + VEIGAR_RADIUS, 300 + DARIUS_RADIUS)])
    def test_formulas_read_the_three_measures_from_their_side(self, load_champion, darius, name, veigars, darius_):
        caster = veigar(load_champion)
        Simulation(caster, darius, distance=300)

        assert [evaluate_formula(name, character.formula_context(ActionType.Q)) for character in (caster, darius)] \
            == [veigars, darius_]


class TestFlight():

    def test_the_casters_radius_counts(self, load_champion, darius):
        caster = veigar(load_champion)
        caster.champion.gameplay_radius = 1000

        flight = hit_distance(DEFAULT_DISTANCE, 1000) / 2200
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
        far_side = 100 + VEIGAR_RADIUS + 2 * DARIUS_RADIUS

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
