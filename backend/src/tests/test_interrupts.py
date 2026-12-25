"""A CC landing meanwhile cancels an attack's windup, breaks a channel or stops a dash; a cast time goes through."""
import pytest
from pydantic import ValidationError

from src.server.models.champion import Champion
from src.server.models.enums import TICK_SECONDS, ActionType, Actor, EffectType, StatusType, to_ticks
from src.server.models.request import Action, Rank
from src.server.models.rule import Buff, Rule, Stage
from src.server.simulation.character import Character
from src.server.simulation.simulation import Simulation
from src.tests.test_group_vladimir import CAST_TICKS, E_RANK_1_MAX, E_RANK_1_MIN, E_TRAVEL_TICKS, magic, results
from src.tests.test_lanes import attack_hits, blue, red, windup_ticks

LEVEL, RANK = 6, Rank(q=3, w=1, e=1, r=1)


def with_cc_at(model: Champion, seconds: float, status: StatusType, duration: float = 1) -> Champion:
    """The champion puts the CC on its enemy `seconds` into the fight."""
    model.passive.rules.append(Rule.parse_obj({"trigger": "on_start", "delay": str(seconds), "actions": [
        {"type_": "Status", "props": {"target": "target", "status": status.value, "duration": str(duration)}}]}))
    return model


def character(model: Champion, **scenario) -> Character:
    return Character(model, LEVEL, RANK, [], scenario=scenario)


class TestWindup:

    def darius_against_cc(self, load_champion, seconds: float, status: StatusType = StatusType.STUN,
                          duration: float = 1) -> tuple[Simulation, Character]:
        darius = character(load_champion("darius"))
        return Simulation(character(with_cc_at(load_champion("vayne"), seconds, status, duration)), darius), darius

    @pytest.mark.parametrize("status", [StatusType.STUN, StatusType.AIRBORNE, StatusType.DISARM, StatusType.POLYMORPH])
    def test_a_cc_in_the_windup_cancels_the_attack_and_it_starts_over_after_it(self, load_champion, status):
        sim, darius = self.darius_against_cc(load_champion, 0.1, status)
        assert to_ticks(0.1) < windup_ticks(darius)

        sim.do_combo([red(ActionType.BA)])

        # Also as the combo's last action.
        assert attack_hits(sim, Actor.RED) == [to_ticks(0.1) + to_ticks(1) + windup_ticks(darius)]

    @pytest.mark.parametrize("status", [StatusType.ROOT, StatusType.SILENCE, StatusType.SLOW, StatusType.TAUNT])
    def test_a_cc_that_allows_attacks_doesnt_cancel(self, load_champion, status):
        sim, darius = self.darius_against_cc(load_champion, 0.1, status)

        sim.do_combo([red(ActionType.BA)])

        assert attack_hits(sim, Actor.RED) == [windup_ticks(darius)]

    def test_a_cc_in_the_launch_tick_is_too_late(self, load_champion):
        darius = character(load_champion("darius"))
        launch = windup_ticks(darius)
        sim = Simulation(character(with_cc_at(load_champion("vayne"), launch * TICK_SECONDS, StatusType.STUN)), darius)

        sim.do_combo([red(ActionType.BA)])

        assert attack_hits(sim, Actor.RED) == [launch]

    def test_the_next_attack_waits_for_the_restarted_one(self, load_champion):
        sim, darius = self.darius_against_cc(load_champion, 0.1)
        restart = to_ticks(0.1) + to_ticks(1)

        sim.do_combo([red(ActionType.BA), red(ActionType.BA)])

        attack_ticks = to_ticks(1 / darius._get_attackspeed())
        assert attack_hits(sim, Actor.RED) == [restart + windup_ticks(darius), restart + attack_ticks + windup_ticks(darius)]

    @pytest.mark.parametrize("status, cancelled", [(StatusType.STUN, False), (StatusType.POLYMORPH, True)])
    def test_an_uncancellable_windup_only_breaks_on_polymorph(self, load_champion, status, cancelled):
        model = load_champion("darius")
        model.passive.buffs.append(Buff(name="steady", uncancellable_windup=True))
        model.passive.rules.append(Rule.parse_obj({"trigger": "on_start", "actions": [
            {"type_": "ApplyBuff", "props": {"buff": "steady", "target": "self"}}]}))
        darius = character(model)
        sim = Simulation(character(with_cc_at(load_champion("vayne"), 0.1, status)), darius)

        sim.do_combo([red(ActionType.BA)])

        restart = to_ticks(0.1) + to_ticks(1) if cancelled else 0
        assert attack_hits(sim, Actor.RED) == [restart + windup_ticks(darius)]


class TestChannel:
    """Tides of Blood channels its charge (1 s by default) and releases the bolts at its end."""

    def vladimir_against_cc(self, load_champion, seconds: float, status: StatusType = StatusType.STUN,
                            duration: float = 1, release: bool = False, cast_time: str = "0",
                            cooldown_on_cast: bool = True) -> tuple[Simulation, Character]:
        model = load_champion("vladimir")
        model.e.stages[0].channel.release = release
        model.e.cast_time = cast_time
        model.e.cooldown_starts_on_cast = cooldown_on_cast
        vladimir = character(model)
        darius = character(with_cc_at(load_champion("darius"), seconds, status, duration))
        return Simulation(vladimir, darius), vladimir

    @pytest.mark.parametrize("status", [StatusType.STUN, StatusType.SILENCE, StatusType.AIRBORNE, StatusType.TAUNT])
    def test_a_cc_breaks_the_channel_and_cancels_its_end(self, load_champion, status):
        sim, _ = self.vladimir_against_cc(load_champion, 0.4, status)

        sim.do_combo([blue(ActionType.E)])

        assert results(sim, ActionType.E, EffectType.DAMAGE) == []
        # The interrupt rules end the health cost: paid at the start and after 0.25 s, not at 0.5 and 0.75 s.
        assert [tick for tick, _ in results(sim, ActionType.E, EffectType.COST)] == [0, to_ticks(0.25)]

    @pytest.mark.parametrize("status", [StatusType.ROOT, StatusType.DISARM, StatusType.SLOW])
    def test_a_cc_that_allows_casts_doesnt_break_it(self, load_champion, status):
        sim, _ = self.vladimir_against_cc(load_champion, 0.4, status)

        sim.do_combo([blue(ActionType.E)])

        assert results(sim, ActionType.E, EffectType.DAMAGE) == [(to_ticks(1) + E_TRAVEL_TICKS, pytest.approx(magic(E_RANK_1_MAX)))]

    def test_a_release_lands_the_end_rules_with_the_charge_so_far(self, load_champion):
        sim, _ = self.vladimir_against_cc(load_champion, 0.4, release=True)

        sim.do_combo([blue(ActionType.E)])

        channeled = to_ticks(0.4) * TICK_SECONDS
        partial = E_RANK_1_MIN + (E_RANK_1_MAX - E_RANK_1_MIN) * channeled
        assert results(sim, ActionType.E, EffectType.DAMAGE) == [(to_ticks(0.4) + E_TRAVEL_TICKS, pytest.approx(magic(partial)))]

    def test_a_cc_during_the_cast_time_doesnt_break_it(self, load_champion):
        sim, _ = self.vladimir_against_cc(load_champion, 0.1, cast_time="0.25")
        assert to_ticks(0.1) < CAST_TICKS

        sim.do_combo([blue(ActionType.E)])

        assert results(sim, ActionType.E, EffectType.DAMAGE) == [
            (CAST_TICKS + to_ticks(1) + E_TRAVEL_TICKS, pytest.approx(magic(E_RANK_1_MAX)))]

    def test_the_next_action_starts_after_the_break(self, load_champion):
        sim, _ = self.vladimir_against_cc(load_champion, 0.4, StatusType.AIRBORNE, duration=0.1)

        sim.do_combo([blue(ActionType.E), blue(ActionType.Q)])

        q_start = to_ticks(0.4) + to_ticks(0.1)  # once the knock-up is over, not at the channel's end
        assert [tick for tick, _ in results(sim, ActionType.Q, EffectType.DAMAGE)] == [q_start + CAST_TICKS]

    @pytest.mark.parametrize("delay", [0, 0.5])
    def test_an_allowed_slot_starts_during_the_channel(self, load_champion, delay):
        sim = Simulation(character(load_champion("vladimir")), character(load_champion("darius")))

        sim.do_combo([blue(ActionType.E), blue(ActionType.W, delay=delay)])

        assert results(sim, ActionType.W, EffectType.COST)[0][0] == to_ticks(delay)  # counted from the channel's start
        assert results(sim, ActionType.E, EffectType.DAMAGE) == [(to_ticks(1) + E_TRAVEL_TICKS, pytest.approx(magic(E_RANK_1_MAX)))]

    def test_other_slots_wait_for_the_channels_end(self, load_champion):
        sim = Simulation(character(load_champion("vladimir")), character(load_champion("darius")))

        sim.do_combo([blue(ActionType.E), blue(ActionType.Q, delay=0.5)])

        assert results(sim, ActionType.Q, EffectType.DAMAGE)[0][0] == to_ticks(1) + to_ticks(0.5) + CAST_TICKS

    def test_a_break_doesnt_move_the_delay_of_an_allowed_slot(self, load_champion):
        sim, _ = self.vladimir_against_cc(load_champion, 0.2, duration=0.1)

        sim.do_combo([blue(ActionType.E), blue(ActionType.W, delay=0.5)])

        assert results(sim, ActionType.W, EffectType.COST)[0][0] == to_ticks(0.5)

    def test_a_cooldown_counted_from_the_channels_end_starts_at_the_break(self, load_champion):
        sim, vladimir = self.vladimir_against_cc(load_champion, 0.4, cooldown_on_cast=False)

        sim.do_combo([blue(ActionType.E)])

        assert vladimir.cooldowns[ActionType.E] == to_ticks(0.4) + vladimir._cooldown_ticks(ActionType.E)


class TestDash:
    """Tumble dashes 300 units; on arrival it empowers the next attack."""

    @pytest.mark.parametrize("status, stopped", [(StatusType.AIRBORNE, True), (StatusType.STUN, False)])
    def test_only_airborne_stops_a_dash(self, load_champion, status, stopped):
        vayne = character(load_champion("vayne"))
        sim = Simulation(vayne, character(with_cc_at(load_champion("darius"), 0.1, status)))

        sim._start()  # Darius' CC rule
        sim.do_action(blue(ActionType.Q))
        sim.tick = to_ticks(1)  # after the arrival, before Tumble's buff runs out
        sim._process_queue()

        assert ("tumble" in vayne.active_buffs) != stopped


def test_channel_rules_need_a_channel():
    with pytest.raises(ValidationError, match="on_channel_end"):
        Stage.parse_obj({"rules": [{"trigger": "on_channel_end", "actions": []}]})


def test_a_stage_cant_dash_and_channel():
    with pytest.raises(ValidationError, match="both dash and channel"):
        Stage.parse_obj({"dash": {"distance": "300", "speed": "900"}, "channel": {"duration": "1"}})
