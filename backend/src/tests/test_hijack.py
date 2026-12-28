import pytest

from src.server.models.ability import ChampionAbility
from src.server.models.champion import Champion
from src.server.models.enums import ActionType, Actor, EffectType, Stat, to_ticks
from src.server.models.request import Action, Rank
from src.server.models.rule import StatModifier
from src.server.simulation.character import Character
from src.server.simulation.data_checks import dry_run
from src.server.simulation.exceptions import NotEnteredError, NotSupportedError
from src.server.simulation.formula import evaluate_formula
from src.server.simulation.setup_hooks import HIJACKED_KEY
from src.server.simulation.simulation import Simulation

STOLEN = ActionType("x1")
HIJACK_CAST = to_ticks(0.25)
HIJACK_COOLDOWN = to_ticks(80)  # rank 1, no ability haste
HIJACK = {
    "name": "Hijack", "cost": "0", "cooldown": "by_rank(80, 55, 30)", "cast_time": "0.25", "setup": "sylas_hijack",
    "validated": True,
    "stages": [{"rules": [{"actions": [{"type_": "ApplyBuff", "props": {"buff": "hijacked", "target": "self"}}]}]}],
    "buffs": [{"name": "hijacked", "duration": "90", "replaces": {"r": HIJACKED_KEY}, "single_use": True}],
}


@pytest.fixture
def sylas_champion(load_champion) -> Champion:
    """Veigar's body with Hijack on R: a caster without buffs of the opponents' names."""
    veigar = load_champion("veigar")
    return veigar.copy(update={"name": "Sylas", "r": ChampionAbility(**veigar.r.dict() | HIJACK)})


def sylas(champion: Champion, opponent: Champion | None, items=()) -> Character:
    return Character(champion, 6, Rank(q=1, w=1, e=1, r=1), list(items), opponent=opponent)


def opponent(load_champion, name: str) -> Character:
    return Character(load_champion(name), 6, Rank(q=1, w=1, e=1, r=1), [])


def r() -> Action:
    return Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.R)


def q_after(seconds: float) -> Action:
    return Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.Q, delay=seconds)


def stolen_damage(sim: Simulation) -> list[tuple[int, float]]:
    return [(event.tick, result.value) for event in sim.effect_list for result in event.result
            if result.type_ == EffectType.DAMAGE and result.actor == Actor.BLUE and result.source == STOLEN]


def magic_penetration(caster: Character, tick: int) -> float:
    return [snapshot for snapshot in caster.stat_log if snapshot.tick <= tick][-1].stats.magic_pen_percent


class TestHijack:

    def test_the_second_r_casts_the_opponents_ult_with_ap_for_ad(self, sylas_champion, load_champion, load_item):
        darius = opponent(load_champion, "darius")
        caster = sylas(sylas_champion, darius.champion, [load_item("hextech_gunblade")])
        sim = Simulation(caster, darius)

        sim.do_combo([r(), r()])

        # Noxian Guillotine: 125 + 0.75 bonus AD at rank 1, true damage; its bonus AD ratio reads 0.4 AP.
        assert stolen_damage(sim) == [(HIJACK_CAST + to_ticks(0.3667), pytest.approx(125 + 0.75 * 0.4 * caster.get_stat(Stat.AP)))]
        assert "hemorrhage" not in darius.active_buffs  # the copy doesn't apply Darius' passive (wiki)


    def test_r_is_hijack_again_with_a_fresh_cooldown_after_the_stolen_ult(self, sylas_champion, load_champion):
        darius = opponent(load_champion, "darius")
        caster = sylas(sylas_champion, darius.champion)
        sim = Simulation(caster, darius)

        sim.do_combo([r(), r()])

        stolen_end = HIJACK_CAST + to_ticks(0.3667)
        assert "hijacked" not in caster.active_buffs
        assert caster.resolve_slot(ActionType.R) == ActionType.R
        assert caster.cooldowns[ActionType.R] == stolen_end + HIJACK_COOLDOWN


    def test_the_hold_running_out_restarts_hijacks_cooldown(self, sylas_champion, load_champion):
        darius = opponent(load_champion, "darius")
        caster = sylas(sylas_champion, darius.champion)
        sim = Simulation(caster, darius)

        sim.do_combo([r(), q_after(95)])

        assert "hijacked" not in caster.active_buffs
        assert caster.cooldowns[ActionType.R] == HIJACK_CAST + to_ticks(90) + HIJACK_COOLDOWN


    def test_a_stolen_recast_keeps_r_until_its_last_stage(self, sylas_champion, load_champion):
        riven = opponent(load_champion, "riven")
        caster = sylas(sylas_champion, riven.champion)
        sim = Simulation(caster, riven)

        sim.do_combo([r(), r(), r()])

        # Blade of the Exile right after Hijack, Wind Slash 0.5 s after it (recast delay); both cast for 0.25 s.
        wind_slash_end = HIJACK_CAST + to_ticks(0.5) + to_ticks(0.25)
        assert len(stolen_damage(sim)) == 1
        assert "hijacked" not in caster.active_buffs
        assert caster.cooldowns[ActionType.R] == wind_slash_end + HIJACK_COOLDOWN


    def test_a_stolen_recast_window_closing_ends_the_hold(self, sylas_champion, load_champion):
        riven = opponent(load_champion, "riven")
        caster = sylas(sylas_champion, riven.champion)
        sim = Simulation(caster, riven)

        sim.do_combo([r(), r(), q_after(20)])
        window_end = HIJACK_CAST + to_ticks(15)

        assert "hijacked" not in caster.active_buffs
        assert caster.cooldowns[ActionType.R] == window_end + HIJACK_COOLDOWN


    def test_ad_ratios_stay_when_the_ult_scales_with_ap(self, sylas_champion, load_champion, load_item):
        gunblade = [load_item("hextech_gunblade")]
        against_riven = sylas(sylas_champion, load_champion("riven"), gunblade)
        against_annie = sylas(sylas_champion, load_champion("annie"), gunblade)
        ap = against_riven.get_stat(Stat.AP)

        def read(caster: Character, formula: str) -> float:
            return evaluate_formula(formula, caster.formula_context(STOLEN))

        assert (read(against_riven, "ad"), read(against_riven, "bonus_ad")) == pytest.approx((0.6 * ap, 0.4 * ap))
        assert read(against_annie, "ad") == pytest.approx(against_annie.get_stat(Stat.AD))
        assert evaluate_formula("ad", against_riven.formula_context(ActionType.Q)) == pytest.approx(against_riven.get_stat(Stat.AD))


    def test_a_stolen_pet_ult_summons_without_the_opponents_passive(self, sylas_champion, load_champion):
        annie = opponent(load_champion, "annie")
        caster = sylas(sylas_champion, annie.champion)
        sim = Simulation(caster, annie)

        sim.do_combo([r(), r()])

        assert stolen_damage(sim)  # Tibbers' burst; Pyromania's stack is left out
        assert "pyromania" not in caster.active_buffs


    def test_the_stolen_ults_passive_part_counts_only_while_held_or_its_pet_lives(self, sylas_champion, load_champion):
        """Annie R's passive magic penetration (practice tool 16.24, rank 1): 0 % before the steal, 10 % while Sylas
        holds Tibbers and while he lives, 0 % after him."""
        annie = opponent(load_champion, "annie")
        caster = sylas(sylas_champion, annie.champion)
        sim = Simulation(caster, annie)
        assert caster.get_stat(Stat.MAGIC_PEN_P) == 0

        sim.do_combo([r(), r()])

        summoned = next(event.tick for event in sim.effect_list for result in event.result if result.source == STOLEN)
        tibbers_end = summoned + to_ticks(45)
        assert magic_penetration(caster, HIJACK_CAST - 1) == 0
        assert magic_penetration(caster, HIJACK_CAST) == pytest.approx(0.1)
        assert magic_penetration(caster, summoned) == pytest.approx(0.1)  # Hijack is back on R, Tibbers lives
        assert magic_penetration(caster, tibbers_end - 1) == pytest.approx(0.1)
        assert magic_penetration(caster, tibbers_end) == 0


    def test_the_stolen_ults_passive_part_ends_when_the_hold_runs_out(self, sylas_champion, load_champion):
        annie = opponent(load_champion, "annie")
        caster = sylas(sylas_champion, annie.champion)
        sim = Simulation(caster, annie)

        sim.do_combo([r(), q_after(95)])

        hold_end = HIJACK_CAST + to_ticks(90)
        assert magic_penetration(caster, hold_end - 1) == pytest.approx(0.1)
        assert magic_penetration(caster, hold_end) == 0


    def test_the_stolen_ults_passive_part_counts_while_its_own_buff_runs(self, sylas_champion, load_champion):
        """Jax' and Master Yi's ults keep their passive part while they are active (wiki); here Riven's gets one."""
        riven = opponent(load_champion, "riven")
        ultimate = riven.champion.r.copy(update={"stats": [StatModifier(stat=Stat.MAGIC_PEN_P, formula="0.1")]})
        caster = sylas(sylas_champion, riven.champion.copy(update={"r": ultimate}))
        sim = Simulation(caster, riven)

        sim.do_combo([r(), r(), r()])

        hold_end = HIJACK_CAST + to_ticks(0.5) + to_ticks(0.25)  # Wind Slash's cast end; the blade itself lasts longer
        assert "hijacked" not in caster.active_buffs
        assert magic_penetration(caster, hold_end) == pytest.approx(0.1)


    def test_shape_shifting_ults_are_not_supported(self, sylas_champion, load_champion):
        with pytest.raises(NotSupportedError, match="replaces abilities"):
            sylas(sylas_champion, load_champion("nidalee"))


    def test_without_an_opponent_there_is_nothing_to_cast(self, sylas_champion, load_champion):
        caster = sylas(sylas_champion, None)
        sim = Simulation(caster, opponent(load_champion, "darius"))

        with pytest.raises(NotEnteredError):
            sim.do_combo([r(), r()])


    def test_the_data_checks_accept_hijack(self, sylas_champion):
        assert dry_run(sylas_champion) == {}

