import json

import pytest

from src.server.models.enums import ActionType, Actor, DamageSubType, EffectType, OriginKind, Stat, to_ticks
from src.server.models.request import Action, Rank
from src.server.models.rule import Buff
from src.server.models.rune import Rune
from src.server.models.summonerspell import Summonerspell
from src.server.simulation.character import Character
from src.server.simulation.exceptions import DataError
from src.server.simulation.simulation import Simulation


# Expected values are calculated by hand from the fixtures (live wiki values).
# Adaptive force: 1 point = 0.6 bonus AD or 1 AP, whichever the champion has more bonus of; a tie goes by adaptive type.
GROWTH_LVL_6 = 3.95
SHARDS = 2 * 9
RIVEN_AD = 64 + 3 * GROWTH_LVL_6
VAYNE_AD = 60 + 2.35 * GROWTH_LVL_6
VEIGAR_AD = 52 + 2.7 * GROWTH_LVL_6
DARIUS_ARMOR = 37 + 5.2 * GROWTH_LVL_6
CONQUEROR_FORCE_LVL_6 = 1.8 + (4 - 1.8) * 5 / 17  # per stack, 1.8 to 4 at 18, linear and on past 18 (practice tool)


def load_rune(name: str) -> Rune:
    with open(f"src/tests/static/test_group/runes/{name}.json", encoding="utf-8") as f:
        return Rune.parse_obj(json.load(f))


def shards() -> list[Rune]:
    return [load_rune("adaptive_force_offense"), load_rune("adaptive_force_flex")]


def physical(raw: float) -> float:
    return raw * 100 / (100 + DARIUS_ARMOR)


def character(load_champion, name: str, items=(), runes=(), **scenario) -> Character:
    return Character(load_champion(name), 6, Rank(q=1, w=1, e=1, r=1), list(items), scenario=scenario, runes=list(runes))


class TestAdaptiveForce():

    def test_physical_champion_without_bonus_gets_ad(self, load_champion):
        riven = character(load_champion, "riven", runes=shards())

        assert riven.get_stat(Stat.AD) == pytest.approx(RIVEN_AD + 0.6 * SHARDS)
        assert riven.get_stat(Stat.AP) == 0


    def test_magic_champion_without_bonus_gets_ap(self, load_champion):
        annie = character(load_champion, "annie", runes=shards())

        assert annie.get_stat(Stat.AP) == pytest.approx(SHARDS)


    def test_more_bonus_ap_than_ad_gives_ap(self, load_champion, load_item):
        # Gunblade: 40 AD, 80 AP.
        riven = character(load_champion, "riven", items=[load_item("hextech_gunblade")], runes=shards())

        assert riven.get_stat(Stat.AP) == pytest.approx(80 + SHARDS)
        assert riven.get_stat(Stat.AD) == pytest.approx(RIVEN_AD + 40)


    def test_champion_passive_ap_doesnt_count(self, load_champion, load_item):
        # 100 Phenomenal Evil stacks are 100 AP from Veigar's passive; BotRK's 40 AD wins the comparison.
        veigar = character(load_champion, "veigar", items=[load_item("blade_of_the_ruined_king")], runes=shards())
        veigar.apply_buff("phenomenal_evil", veigar, 100, 0)

        assert veigar.get_stat(Stat.AD) == pytest.approx(VEIGAR_AD + 40 + 0.6 * SHARDS)
        assert veigar.get_stat(Stat.AP) == pytest.approx(100)


    def test_tie_without_adaptive_type_is_an_error(self, load_champion):
        champion = load_champion("riven")
        champion.adaptive_type = None
        riven = Character(champion, 6, Rank(q=1, w=1, e=1, r=1), [], runes=shards())

        with pytest.raises(DataError, match="adaptive type"):
            riven.get_stat(Stat.AD)


# Adaptive damage: physical with more bonus AD than AP, magic with more AP, a tie goes by adaptive type (wiki).
class TestAdaptiveDamage():

    @pytest.mark.parametrize("name, expected", [("riven", DamageSubType.PHYSIC), ("annie", DamageSubType.MAGIC)])
    def test_tie_goes_by_adaptive_type(self, load_champion, name, expected):
        assert character(load_champion, name).resolve_damage_sub_type(DamageSubType.ADAPTIVE) == expected


    def test_more_ap_than_bonus_ad_is_magic(self, load_champion, load_item):
        # Gunblade: 40 AD, 80 AP.
        riven = character(load_champion, "riven", items=[load_item("hextech_gunblade")])

        assert riven.resolve_damage_sub_type(DamageSubType.ADAPTIVE) == DamageSubType.MAGIC


    def test_champion_passive_ap_counts(self, load_champion, load_item):
        # Unlike adaptive force: Veigar's 100 AP from his passive beat BotRK's 40 AD.
        veigar = character(load_champion, "veigar", items=[load_item("blade_of_the_ruined_king")])
        veigar.apply_buff("phenomenal_evil", veigar, 100, 0)

        assert veigar.resolve_damage_sub_type(DamageSubType.ADAPTIVE) == DamageSubType.MAGIC


    @pytest.mark.parametrize("sub_type", [DamageSubType.PHYSIC, DamageSubType.MAGIC, DamageSubType.TRUE])
    def test_other_sub_types_stay(self, load_champion, sub_type):
        assert character(load_champion, "annie").resolve_damage_sub_type(sub_type) == sub_type


    def test_tie_without_adaptive_type_is_an_error(self, load_champion):
        champion = load_champion("riven")
        champion.adaptive_type = None
        riven = Character(champion, 6, Rank(q=1, w=1, e=1, r=1), [])

        with pytest.raises(DataError, match="adaptive damage"):
            riven.resolve_damage_sub_type(DamageSubType.ADAPTIVE)


    def test_is_mitigated_instead_of_true_damage(self, load_champion):
        # Electrocute's damage rules entered as adaptive: Riven without bonus AD or AP is a tie, so physical.
        with open("src/tests/static/test_group/runes/electrocute.json", encoding="utf-8") as f:
            text = f.read().replace('"Physical"', '"Adaptive"').replace('"Magic"', '"Adaptive"')
        riven = Character(load_champion("riven"), 6, Rank(q=3, w=1, e=0, r=0), [], runes=[Rune.parse_raw(text)])
        sim = Simulation(riven, character(load_champion, "darius"))

        sim.do_combo([blue(ActionType.Q)] * 3)

        assert [(value, sub_type) for _, value, sub_type in strikes(sim)] == [
            (pytest.approx(physical(ELECTROCUTE_LVL_6)), DamageSubType.PHYSIC)]


class TestConqueror():

    @pytest.mark.parametrize("name, ad, stacks_per_hit", [("riven", RIVEN_AD, 2), ("vayne", VAYNE_AD, 1)])
    def test_attacks_stack_melee_2_ranged_1(self, load_champion, name, ad, stacks_per_hit):
        # Ranks 0: no Vayne W proc, no Riven abilities.
        attacker = Character(load_champion(name), 6, Rank(q=0, w=0, e=0, r=0), [], runes=[load_rune("conqueror")])
        sim = Simulation(attacker, character(load_champion, "darius"))

        sim.do_combo([Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.BA)] * 2)

        # The first hit gives the stacks, the second already uses them.
        attacks = [result.value for event in sim.effect_list for result in event.result
                   if result.origin.name == "BA" and result.type_ == EffectType.DAMAGE]
        assert attacks == [pytest.approx(physical(ad)), pytest.approx(physical(ad + 0.6 * stacks_per_hit * CONQUEROR_FORCE_LVL_6))]


DARIUS_MR = 32 + 2.05 * GROWTH_LVL_6
DARIUS_MAX_HP = 652 + 114 * GROWTH_LVL_6
ANNIE_R_PEN = 0.1
TIBBERS = Actor("blue.tibbers")


def magic(raw: float) -> float:
    return raw * 100 / (100 + DARIUS_MR * (1 - ANNIE_R_PEN))


def blue(action_type: ActionType) -> Action:
    return Action(actor=Actor.BLUE, target=Actor.RED, action_type=action_type)


def damage_values(sim: Simulation, name: str, actor: Actor = Actor.BLUE) -> list[float]:
    return [result.value for event in sim.effect_list for result in event.result
            if result.origin.name == name and result.actor == actor and result.type_ == EffectType.DAMAGE]


class TestConquerorStacks():

    # Practice tool, Aatrox (bonus AD per stack, one decimal): 1.1 at level 1, 1.5 at 6, 2.4 at 18, 2.5 at 19, 2.6 at 20.
    @pytest.mark.parametrize("level, shown", [(1, 1.1), (6, 1.5), (18, 2.4), (19, 2.5), (20, 2.6)])
    def test_ad_per_stack_grows_linearly_and_past_18(self, load_champion, level, shown):
        rank = Rank(q=0, w=0, e=0, r=0)
        plain = Character(load_champion("riven"), level, rank, [])
        riven = Character(load_champion("riven"), level, rank, [], runes=[load_rune("conqueror")])
        riven.apply_buff("conqueror", riven, 1, 0)

        assert round(riven.get_stat(Stat.AD) - plain.get_stat(Stat.AD), 1) == shown


    def test_every_cast_stacks(self, load_champion):
        riven = Character(load_champion("riven"), 6, Rank(q=3, w=0, e=0, r=0), [], runes=[load_rune("conqueror")])
        sim = Simulation(riven, character(load_champion, "darius"))

        sim.do_combo([blue(ActionType.Q)] * 3 + [blue(ActionType.BA)])

        # Three Broken Wings casts are three cast instances: 2 stacks each.
        assert damage_values(sim, "BA") == [pytest.approx(physical(RIVEN_AD + 0.6 * 6 * CONQUEROR_FORCE_LVL_6))]


    def test_one_cast_stacks_once_every_4_seconds_and_pet_attacks_dont_stack(self, load_champion):
        # Summer's Last Tibbers: R's hit gives 2 stacks; the aura shares R's cast instance (no stacks within 4 s),
        # Tibbers' attacks are pet basic damage (none). So Q, cast right after R, sees 2 stacks (AP: Annie is magic).
        annie = Character(load_champion("annie"), 6, Rank(q=3, w=1, e=1, r=1), [], runes=[load_rune("conqueror")])
        sim = Simulation(annie, character(load_champion, "darius"))

        sim.do_combo([blue(ActionType.R), blue(ActionType.Q)])

        assert damage_values(sim, "Q") == [pytest.approx(magic(170 + 0.8 * 2 * CONQUEROR_FORCE_LVL_6))]


    # Practice tool 16.24: Ignite gives 2 stacks on the cast, its ticks neither add stacks nor refresh them.
    def test_ignite_stacks_on_the_cast_and_its_ticks_dont_refresh(self, load_champion):
        with open("src/tests/static/test_group/summonerspells/ignite.json", encoding="utf-8") as f:
            ignite = Summonerspell.parse_obj(json.load(f))
        riven = Character(load_champion("riven"), 6, Rank(q=0, w=0, e=0, r=0), [], runes=[load_rune("conqueror")],
                          summonerspells=[ignite])
        sim = Simulation(riven, character(load_champion, "darius"))

        response = sim.do_combo([blue(ActionType.S1)])

        conqueror = [record for record in response.buffs if record.name == "conqueror"]
        assert [(record.start, record.end, record.stacks) for record in conqueror] == [(0, to_ticks(5), [(0, 2)])]


    # Practice tool 16.24, Malzahar E: the ticks of a cast that already gave its stacks don't refresh them.
    def test_later_ticks_of_the_same_cast_dont_refresh(self, load_champion):
        nidalee = Character(load_champion("nidalee"), 6, Rank(q=0, w=1, e=0, r=1), [], runes=[load_rune("conqueror")])
        sim = Simulation(nidalee, character(load_champion, "darius"))

        response = sim.do_combo([blue(ActionType.W)])

        [conqueror] = [record for record in response.buffs if record.name == "conqueror"]
        ticks = [event.tick for event in sim.effect_list for result in event.result
                 if result.origin.name == "W" and result.type_ == EffectType.DAMAGE]
        assert len(ticks) == 4
        assert (conqueror.start, conqueror.end, conqueror.stacks) == (ticks[0], ticks[0] + to_ticks(5), [(ticks[0], 2)])


    def test_every_spin_of_garens_judgment_stacks(self, load_champion):
        # Bushwhack's ticks stand in for the spins: one cast that hits several times while `judgment` runs.
        champion = load_champion("nidalee")
        champion.passive.buffs.append(Buff(name="judgment"))
        nidalee = Character(champion, 6, Rank(q=0, w=1, e=0, r=1), [], runes=[load_rune("conqueror")])
        nidalee.apply_buff("judgment", nidalee, 1, 0)
        sim = Simulation(nidalee, character(load_champion, "darius"))
        response = sim.do_combo([blue(ActionType.W)])

        ticks = [event.tick for event in response.effect_list for result in event.result if result.type_ == EffectType.DAMAGE]
        [conqueror] = [record for record in response.buffs if record.name == "conqueror"]
        assert len(ticks) > 1
        assert conqueror.stacks == [(tick, 2 * count) for count, tick in enumerate(ticks, start=1)]


    def test_heals_from_the_hit_after_the_12th_stack(self, load_champion):
        riven = Character(load_champion("riven"), 6, Rank(q=0, w=0, e=0, r=0), [], runes=[load_rune("conqueror")])
        riven.apply_buff("conqueror", riven, 10, 0)
        riven.current_hp = 100
        sim = Simulation(riven, character(load_champion, "darius"))

        sim.do_combo([blue(ActionType.BA)] * 2)

        second_attack = physical(RIVEN_AD + 0.6 * 12 * CONQUEROR_FORCE_LVL_6)
        heals = [result.value for event in sim.effect_list for result in event.result
                 if result.origin.kind == OriginKind.RUNE and result.type_ == EffectType.HEAL]
        assert heals == [pytest.approx(0.08 * second_attack)]


class TestPetDamageForTheOwner():

    def test_tibbers_triggers_the_collectors_execute(self, load_champion, load_item):
        annie = Character(load_champion("annie"), 6, Rank(q=3, w=1, e=1, r=1), [load_item("the_collector")])
        darius = character(load_champion, "darius")
        # After R's hit (150 magic) Darius is 8 health above 5 %; Tibbers' first attack (30 magic) takes him below.
        darius.current_hp = magic(150) + 0.05 * DARIUS_MAX_HP + 8
        sim = Simulation(annie, darius)

        sim.do_combo([blue(ActionType.R)])

        executes = [event.tick for event in sim.effect_list for result in event.result if result.origin.name == "The Collector"]
        pet_hits = {event.tick for event in sim.effect_list for result in event.result
                    if result.actor == TIBBERS and result.type_ == EffectType.DAMAGE}
        assert len(executes) == 1 and executes[0] in pet_hits


ELECTROCUTE_LVL_6 = 70 + 10 * 5  # CDragon's TotalDamage: 70 to 240 at level 18, 10 per level
STRIKE_DELAY = 8  # 0.25 s


def strikes(sim: Simulation) -> list[tuple[int, float, object]]:
    return [(event.tick, result.value, result.damage_sub_type) for event in sim.effect_list for result in event.result
            if result.origin.name == "Electrocute" and result.type_ == EffectType.DAMAGE]


def riven_with_electrocute(load_champion, items=()) -> Character:
    return Character(load_champion("riven"), 6, Rank(q=3, w=1, e=0, r=0), list(items), runes=[load_rune("electrocute")])


class TestElectrocute():

    def test_three_casts_strike_after_0_25_seconds(self, load_champion):
        sim = Simulation(riven_with_electrocute(load_champion), character(load_champion, "darius"))

        sim.do_combo([blue(ActionType.Q)] * 3)

        # Broken Wings hits at 8, 24 and 40 (each recast as soon as the lock allows); no bonus AD or AP is a tie, so magic.
        darius_mr_magic = ELECTROCUTE_LVL_6 * 100 / (100 + DARIUS_MR)
        assert strikes(sim) == [(40 + STRIKE_DELAY, pytest.approx(darius_mr_magic), DamageSubType.MAGIC)]


    def test_a_hit_on_the_end_tick_of_the_counter_still_counts(self, load_champion):
        sim = Simulation(riven_with_electrocute(load_champion), character(load_champion, "darius"))

        # Broken Wings hits at 8, 24 and 99; the counter from the first hit ends at 8 + 91 (3 s) = 99.
        late_q = Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.Q, delay=2.2)
        sim.do_combo([blue(ActionType.Q), blue(ActionType.Q), late_q])

        assert [tick for tick, _, _ in strikes(sim)] == [8 + to_ticks(3) + STRIKE_DELAY]


    def test_damage_and_stun_of_one_cast_are_one_stack(self, load_champion):
        sim = Simulation(riven_with_electrocute(load_champion), character(load_champion, "darius"))

        # Ki Burst (damage and stun at 0) is one stack; the Broken Wings hits at 16 and 32 bring the other two.
        sim.do_combo([blue(ActionType.W), blue(ActionType.Q), blue(ActionType.Q)])

        assert [tick for tick, _, _ in strikes(sim)] == [32 + STRIKE_DELAY]


    def test_crowd_control_without_damage_stacks(self, load_champion):
        veigar = Character(load_champion("veigar"), 6, Rank(q=3, w=1, e=1, r=1), [], runes=[load_rune("electrocute")])
        sim = Simulation(veigar, character(load_champion, "darius"))

        # Baleful Strike hits at 18, Event Horizon stuns at 25 (no damage), Dark Matter lands at 54.
        sim.do_combo([blue(ActionType.E), blue(ActionType.Q), blue(ActionType.W)])

        # By then Veigar has 3 Phenomenal Evil stacks (3 AP).
        expected = (ELECTROCUTE_LVL_6 + 0.05 * 3) * 100 / (100 + DARIUS_MR)
        assert strikes(sim) == [(54 + STRIKE_DELAY, pytest.approx(expected), DamageSubType.MAGIC)]


    def test_20_second_cooldown(self, load_champion):
        sim = Simulation(riven_with_electrocute(load_champion), character(load_champion, "darius"))

        sim.do_combo([blue(ActionType.Q)] * 3 + [blue(ActionType.BA)] * 3)

        assert len(strikes(sim)) == 1


    @pytest.mark.parametrize("interval, strikes_", [("1", 1), ("0 * level", 0)])
    def test_only_a_ticking_buff_is_a_dot(self, load_champion, interval, strikes_):
        # Two Broken Wings hits and Ignite: a DoT is the third stack. An interval formula that evaluates to 0 never ticks.
        with open("src/tests/static/test_group/summonerspells/ignite.json", encoding="utf-8") as f:
            ignite = Summonerspell.parse_raw(f.read().replace('"interval": "1"', f'"interval": "{interval}"'))
        riven = Character(load_champion("riven"), 6, Rank(q=3, w=1, e=0, r=0), [], runes=[load_rune("electrocute")],
                          summonerspells=[ignite])
        sim = Simulation(riven, character(load_champion, "darius"))

        sim.do_combo([blue(ActionType.Q), blue(ActionType.Q), blue(ActionType.S1)])

        assert len(strikes(sim)) == strikes_


    def test_physical_when_the_ad_part_is_bigger(self, load_champion, load_item):
        riven = riven_with_electrocute(load_champion, items=[load_item("blade_of_the_ruined_king")])
        sim = Simulation(riven, character(load_champion, "darius"))

        sim.do_combo([blue(ActionType.Q)] * 3)

        assert [(value, sub_type) for _, value, sub_type in strikes(sim)] == [
            (pytest.approx(physical(ELECTROCUTE_LVL_6 + 0.1 * 40)), DamageSubType.PHYSIC)]


    def test_tibbers_attacks_stack(self, load_champion):
        annie = Character(load_champion("annie"), 6, Rank(q=3, w=1, e=1, r=1), [], runes=[load_rune("electrocute")])
        sim = Simulation(annie, character(load_champion, "darius"))

        # R's hit is one stack, Tibbers' attacks (pet damage) bring the other two.
        sim.do_combo([blue(ActionType.R)])

        assert len(strikes(sim)) == 1
