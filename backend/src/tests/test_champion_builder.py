import json
from datetime import datetime
from pathlib import Path

import pytest

from src.server.loader.champion_builder import (SLOTS, add_missing_values, apply_loader_part, build_champion, champion_classes,
                                                champion_stats, default_cast_time, default_cost_resource, extra_spells,
                                                initial_structure, loaded_spells, missiles, missing_cooldowns, pet_characters,
                                                pet_records, rank_levels, spell_choices, spell_icons, spell_sources,
                                                wiki_mismatches)
from src.server.loader.champion_source import champion_strings, parse_champion_data, parse_wiki_templates
from src.server.models.ability import ExtraAbility
from src.server.models.champion import RawChampion, WikiTemplate
from src.server.models.enums import AdaptiveType, ChampionClass, CostResource, RangeType, ResourceType, Role
from src.server.models.json_validation import ChampionJson
from src.server.models.pet import Pet


CDRAGON = Path(__file__).parent / "static" / "cdragon"
VEIGAR_RANKS = {"q": 5, "w": 5, "e": 5, "r": 3}


def fixture(name: str) -> dict:
    return json.loads((CDRAGON / name).read_text(encoding="utf-8"))


def raw_champion(champion_id: str, wiki: bool = False) -> RawChampion:
    name = champion_id.lower()
    return RawChampion(
        champion_id=champion_id, patch="16.23.1", build="16.23.1", fetched_at=datetime(2026, 11, 24),
        cdragon=fixture(f"{name}.bin.json"), strings=fixture(f"{name}.strings.json")["entries"],
        wiki=parse_wiki_templates(fixture(f"{name}.wiki.json")) if wiki else {},
    )


@pytest.fixture
def veigar_spells():
    return loaded_spells(raw_champion("Veigar", wiki=True), VEIGAR_RANKS)


class TestLoadedSpells():

    def test_slots_come_from_the_champion_record(self, veigar_spells):
        assert {slot: spell.script_name for slot, spell in veigar_spells.items()} == {
            "q": "VeigarBalefulStrike", "w": "VeigarDarkMatter", "e": "VeigarEventHorizon", "r": "VeigarR",
            "passive": "VeigarPassive"}


    def test_name_and_tooltip(self, veigar_spells):
        strike = veigar_spells["q"]

        assert strike.name == "Baleful Strike"
        assert "<magicDamage>@TotalDamage@ magic damage</magicDamage>" in strike.tooltip


    def test_tooltip_key_may_differ_from_the_spell(self):
        # Darius Q is the spell DariusCleave, its texts are Spell_DariusQ_*.
        spells = loaded_spells(raw_champion("Darius"), {"q": 5, "w": 5, "e": 5, "r": 3})

        assert spells["q"].script_name == "DariusCleave"
        assert spells["q"].name == "Decimate"
        assert spells["q"].tooltip


    def test_values_use_each_slots_ranks(self, veigar_spells):
        assert veigar_spells["r"].values.values["BaseDamage"] == "by_rank(175, 250, 325)"
        assert veigar_spells["passive"].values.values["APPerStack"] == "1"


    def test_wiki_template_per_slot(self, veigar_spells):
        assert veigar_spells["q"].wiki.title == "Template:Data Veigar/Baleful Strike"
        assert veigar_spells["passive"].wiki.title == "Template:Data Veigar/Phenomenal Evil Power"


    def test_missing_wiki_blocks_nothing(self):
        spells = loaded_spells(raw_champion("Veigar"), VEIGAR_RANKS)

        assert spells["q"].wiki is None
        assert spells["q"].values.values


def wiki_pages(*pages: tuple[str, str]) -> dict[str, WikiTemplate]:
    return {f"Template:Data {name}": WikiTemplate(title=f"Template:Data {name}", revision_id=1, text=text)
            for name, text in pages}


def titles(source) -> list[str]:
    return [template.title.split("/", 1)[1] for template in source.wiki]


class TestWikiTemplates():

    @pytest.mark.parametrize("redirect", [
        "#REDIRECT [[Template:Data Veigar/Baleful Strike]]", "#redirect [[Template:Data Veigar/Baleful_Strike]]",
        "#REDIRECT [[Template: Data Veigar/Baleful Strike]]\n[[Category:Ability Redirects]]"])
    def test_the_slot_page_redirects_in_any_spelling(self, redirect):
        raw = raw_champion("Veigar").copy(update={"wiki": wiki_pages(
            ("Veigar/Q", redirect), ("Veigar/Baleful Strike", "|skill = Q"))})

        assert titles(spell_sources(raw)["q"]) == ["Baleful Strike"]


    def test_a_recast_follows_its_slots_own_template(self):
        # Sylas' Abduct is fetched with the other "Data Sylas/…" pages; it names the template it follows.
        raw = raw_champion("Veigar").copy(update={"wiki": wiki_pages(
            ("Veigar/Q", "#REDIRECT [[Template:Data Veigar/Baleful Strike]]"),
            ("Veigar/Baleful Strike", "|skill = Q"), ("Veigar/Second Strike", "|skill = Q\n|pre-blurb = Veigar/Baleful_Strike"),
            ("Veigar/Old Strike", "|skill = Q"))})

        assert titles(spell_sources(raw)["q"]) == ["Baleful Strike", "Second Strike"]


    def test_a_later_part_of_riots_name_is_a_recast(self):
        # Riot's "Abscond / Abduct"; Lee Sin's and Rek'Sai's recasts have no `pre-blurb`.
        strings = raw_champion("Veigar").strings | {"spell_veigarbalefulstrike_name": "Baleful Strike / Abduct"}
        raw = raw_champion("Veigar").copy(update={"strings": strings, "wiki": wiki_pages(
            ("Veigar/Q", "#REDIRECT [[Template:Data Veigar/Baleful Strike]]"),
            ("Veigar/Baleful Strike", "|skill = Q"), ("Veigar/Abduct", "|skill = Q"))})

        assert titles(spell_sources(raw)["q"]) == ["Baleful Strike", "Abduct"]


def nidalee_extras(load_champion, *spells: str | None) -> list[ExtraAbility]:
    extras = load_champion("nidalee").extra_abilities
    return [extra.copy(update={"spell": spell}) for extra, spell in zip(extras, spells)]


def cougar_reading_takedown() -> RawChampion:
    """Nidalee whose R reads a value of the Takedown spell, like Elise R reads her spider E (16.23)."""
    raw = raw_champion("Nidalee")
    cougar = next(record for record in raw.cdragon.values()
                  if isinstance(record, dict) and record.get("mScriptName") == "AspectOfTheCougar")
    part = {"SourceObject": "Characters/Nidalee/Spells/TakedownAbility/Takedown", "DataValue": "BuffDuration",
            "__type": "ExternalNamedDataValueCalculationPart"}
    calculations = cougar["mSpell"].setdefault("mSpellCalculations", {})
    calculations["ReadsTakedown"] = {"__type": "GameCalculation", "mFormulaParts": [part]}
    return raw


def aphelios_like_nidalee() -> RawChampion:
    """Nidalee whose Pounce has no name and shows another spell's tooltip, like Aphelios' Severum Q (16.23)."""
    raw = raw_champion("Nidalee")
    pounce = next(record for record in raw.cdragon.values()
                  if isinstance(record, dict) and record.get("mScriptName") == "Pounce")
    pounce["mSpell"]["mClientData"] = {"mUseTooltipFromAnotherSpell": "Characters/Nidalee/Spells/Swipe"}
    return raw


class TestExtraSpells():

    def test_an_extra_ability_takes_the_spell_it_names(self, load_champion):
        extras = nidalee_extras(load_champion, "Takedown", "Pounce", "Swipe")

        spells = loaded_spells(raw_champion("Nidalee"), {"r": 4}, extras)

        assert {slot: spell.name for slot, spell in spells.items() if slot.startswith("x")} == {
            "x1": "Takedown / Javelin Toss", "x2": "Pounce / Bushwhack", "x3": "Swipe / Primal Surge"}
        assert spells["x1"].values.values["BuffDuration"] == "10"
        assert "@spell.AspectOfTheCougar:TotalTakedownDamage@" in spells["x1"].tooltip


    def test_an_extra_ability_without_a_spell_keeps_the_slots_in_order(self, load_champion):
        extras = nidalee_extras(load_champion, None, "Pounce", "NoSuchSpell")

        assert set(extra_spells(raw_champion("Nidalee"), extras)) == {"x2"}


    def test_the_wiki_page_is_found_by_the_spells_name(self, load_champion):
        template = WikiTemplate(title="Template:Data Nidalee/Takedown", revision_id=1, text="|skill = Q")
        raw = raw_champion("Nidalee").copy(update={"wiki": {template.title: template}})

        sources = spell_sources(raw, nidalee_extras(load_champion, "Takedown"))

        assert sources["takedown"].record["mScriptName"] == "Takedown"
        assert sources["takedown"].wiki == [template]


    def test_a_later_name_part_held_by_an_extra_ability_stays_there(self, load_champion):
        # Riot's "Javelin Toss / Takedown": Takedown is the cougar form's spell, not a recast of Javelin Toss.
        raw = raw_champion("Nidalee").copy(update={"wiki": wiki_pages(
            ("Nidalee/Q", "#REDIRECT [[Template:Data Nidalee/Javelin Toss]]"),
            ("Nidalee/Javelin Toss", "|skill = Q"), ("Nidalee/Takedown", "|skill = Q"))})

        sources = spell_sources(raw, nidalee_extras(load_champion, "Takedown"))

        assert titles(sources["q"]) == ["Javelin Toss"]
        assert titles(sources["takedown"]) == ["Takedown"]


    def test_spell_choices_are_the_named_spells_outside_the_slots(self):
        choices = spell_choices(raw_champion("Nidalee"))

        assert [(choice.spell, choice.icon) for choice in choices] == [
            ("Pounce", "nidalee_w2"), ("Swipe", "nidalee_e2"), ("Takedown", "nidalee_q2")]


    def test_a_spell_without_a_name_is_a_choice_if_it_borrows_a_tooltip(self):
        choices = spell_choices(aphelios_like_nidalee())

        assert [(choice.spell, choice.name) for choice in choices] == [
            ("Swipe", "Swipe / Primal Surge"), ("Takedown", "Takedown / Javelin Toss"), ("Pounce", "")]


    def test_a_text_the_game_picks_at_runtime_counts_as_none(self, load_champion):
        raw = raw_champion("Nidalee")
        raw.strings |= {"Spell_Pounce_Name": "{{ Spell_ApheliosQ_Name_@f7@ }}",
                        "Spell_Pounce_Tooltip": " {{ Spell_ApheliosQ_Tooltip_@f3@ }}"}

        pounce = extra_spells(raw, nidalee_extras(load_champion, None, "Pounce"))["x2"]

        assert (pounce.name, pounce.tooltip) == ("", "")
        assert ("Pounce", "") in [(choice.spell, choice.name) for choice in spell_choices(raw)]


    def test_an_extra_ability_without_a_spell_name_finds_the_wiki_by_its_own(self, load_champion):
        # Aphelios' "Severum" finds the weapon's page, and its Q's page names that one as the page it follows.
        raw = aphelios_like_nidalee().copy(update={"wiki": wiki_pages(
            ("Nidalee/Severum", "|skill = A"), ("Nidalee/Onslaught", "|skill = Q\n|pre-blurb = Nidalee/Severum"))})
        extras = nidalee_extras(load_champion, None, "Pounce")
        extras[1].name = "Severum"

        assert titles(spell_sources(raw, extras)[extras[1].key]) == ["Severum", "Onslaught"]
        assert extra_spells(raw, extras)["x2"].wiki.title == "Template:Data Nidalee/Severum"


    def test_a_value_of_an_extra_abilitys_spell_refers_to_its_slot(self, load_champion):
        raw = cougar_reading_takedown()

        spells = loaded_spells(raw, {"r": 4}, nidalee_extras(load_champion, "Takedown"))

        assert spells["r"].values.values["ReadsTakedown"] == "x1.BuffDuration"


    def test_a_value_of_a_spell_no_slot_holds_stays_reported(self):
        spells = loaded_spells(cougar_reading_takedown(), {"r": 4})

        assert "ReadsTakedown" in spells["r"].values.unsupported


    def test_missing_values_are_added_and_existing_ones_stay(self, load_champion):
        nidalee = load_champion("nidalee")
        nidalee.r.values = {"BaseDamage": "999"}
        spells = loaded_spells(cougar_reading_takedown(), {"r": 4}, nidalee_extras(load_champion, "Takedown"))

        add_missing_values(nidalee, spells)

        assert nidalee.r.values["BaseDamage"] == "999"
        assert nidalee.r.values["ReadsTakedown"] == "x1.BuffDuration"


    def test_the_loaders_part_reaches_the_extra_abilities(self, load_champion):
        nidalee = load_champion("nidalee")
        nidalee.extra_abilities = nidalee_extras(load_champion, "Takedown")
        nidalee.extra_abilities[0].name, nidalee.extra_abilities[0].values = "Old name", {}

        apply_loader_part(nidalee, extra_spells(raw_champion("Nidalee"), nidalee.extra_abilities))

        assert nidalee.extra_abilities[0].name == "Takedown / Javelin Toss"
        assert nidalee.extra_abilities[0].values["TotalADRatio"] == "0.75"


class TestMissiles():

    @staticmethod
    def spell(name: str, movement: dict, **spell) -> dict:
        return {"mScriptName": name, "mSpell": {"mMissileSpec": {"movementComponent": movement}, **spell}}

    @pytest.fixture
    def cdragon(self):
        return {
            "record": {"__type": "CharacterRecord", "mCharacterName": "Ahri"},
            "a": self.spell("AhriBasicAttack", {"__type": "FixedSpeedMovement", "mSpeed": 1750.0}),
            "b": self.spell("AhriCritAttack", {"__type": "FixedSpeedMovement", "mSpeed": 1750.0}),
            "q": self.spell("AhriQMissile", {"__type": "AcceleratingMovement", "mInitialSpeed": 2500.0, "mAcceleration": -3200.0,
                                             "mMinSpeed": 400.0, "mMaxSpeed": 2500.0}, castRange=[1000.0], mLineWidth=100.0),
            "w": self.spell("AhriWMissile", {"__type": "CircleMovement", "mLinearVelocity": 900.0, "mLifetime": 5.0,
                                             "mStartBoneName": "chest"}),
            "e": self.spell("JinxEHit", {"__type": "FixedTimeMovement", "mTravelTime": 0.4000000059604645}),
            "no missile": {"mScriptName": "AhriE", "mSpell": {}},
        }


    def test_copies_of_the_basic_attack_are_left_out(self, cdragon):
        assert set(missiles(cdragon)) == {"AhriQMissile", "AhriWMissile", "JinxEHit"}


    def test_decelerating_missile(self, cdragon):
        q = missiles(cdragon)["AhriQMissile"]
        assert (q.speed, q.acceleration, q.min_speed, q.max_speed, q.range, q.width) == (2500, -3200, 400, 2500, 1000, 100)
        assert q.other == {}


    def test_kinds_the_simulation_cant_fly_keep_their_numbers(self, cdragon):
        assert missiles(cdragon)["AhriWMissile"].other == {"mLinearVelocity": 900, "mLifetime": 5}


    def test_fixed_travel_time_loses_the_float_noise(self, cdragon):
        assert missiles(cdragon)["JinxEHit"].travel_time == 0.4


class TestBuildChampion():

    @pytest.fixture
    def veigar(self):
        return build_champion(raw_champion("Veigar", wiki=True), ChampionJson(**fixture("veigar.ddragon.json")))


    def test_list_data_comes_from_data_dragon(self, veigar):
        assert (veigar.key, veigar.name, veigar.champion_id) == ("45", "Veigar", "Veigar")
        assert veigar.resource_type == ResourceType.MANA
        assert [veigar.q.maxrank, veigar.r.maxrank] == [5, 3]
        assert veigar.image.full == "Veigar.png"
        assert veigar.r.image.full == "VeigarR.png"


    def test_the_spell_shield_flag_comes_from_the_wiki(self, veigar):
        assert [veigar.q.blocked_by_spell_shield, veigar.r.blocked_by_spell_shield] == [True, True]
        assert not veigar.passive.blocked_by_spell_shield  # his passive's template has no `spellshield`


    def test_new_abilities_cost_mana_and_take_the_wikis_cast_time(self, veigar):
        assert [veigar.q.cost_resource, veigar.r.cost_resource] == [CostResource.MANA, CostResource.MANA]
        assert [veigar.q.cast_time, veigar.r.cast_time] == ["0.25", "0.25"]


    def test_missiles_come_from_the_spell_objects_without_the_basic_attacks(self, veigar):
        assert set(veigar.missiles) == {"VeigarBalefulStrikeMis", "VeigarR"}
        r = veigar.missiles["VeigarR"]
        assert (r.movement, r.speed, r.acceleration, r.max_speed, r.range) == ("AcceleratingMovement", 500, 4000, 4000, 650)
        assert (veigar.missiles["VeigarBalefulStrikeMis"].speed, veigar.missiles["VeigarBalefulStrikeMis"].width) == (2200, 70)


    def test_stats_and_values_come_from_cdragon(self, veigar):
        assert veigar.hp == champion_stats(fixture("veigar.bin.json"))["hp"]
        assert veigar.q.values["BaseDamage"] == "by_rank(80, 120, 160, 200, 240)"
        assert "@TotalDamage@" in veigar.q.tooltip
        assert veigar.passive.values["APPerStack"] == "1"


    def test_names_come_from_cdragon(self):
        entry = ChampionJson(**fixture("veigar.ddragon.json"))
        entry.passive.name = entry.spells[0].name = "Data Dragon name"

        veigar = build_champion(raw_champion("Veigar"), entry)

        assert [veigar.passive.name, veigar.q.name] == ["Phenomenal Evil Power", "Baleful Strike"]


    def test_patch_comes_from_the_raw_data(self, veigar):
        assert veigar.patch == "16.23.1"


    def test_abilities_start_with_the_default_structure_and_no_rules(self, veigar):
        assert (veigar.q.cost, veigar.q.cooldown) == ("mana", "cooldownTime")
        assert veigar.q.stages == [] and veigar.q.rules == []
        assert not veigar.validated and not veigar.q.validated


    def test_missing_cdragon_name_falls_back_to_data_dragon(self):
        raw = raw_champion("Veigar")
        raw.strings = {}

        veigar = build_champion(raw, ChampionJson(**fixture("veigar.ddragon.json")))

        assert veigar.q.name == "Baleful Strike"
        assert veigar.passive.name == "Phenomenal Evil Power"


class TestClasses():

    def test_main_class_first(self):
        assert champion_classes(raw_champion("Vayne").cdragon) == [ChampionClass.MARKSMAN, ChampionClass.ASSASSIN]


    def test_a_champion_may_have_only_one(self):
        assert champion_classes(raw_champion("Veigar").cdragon) == [ChampionClass.MAGE]


def champion_data(champion_id: str) -> dict:
    return parse_champion_data((CDRAGON / "champion_data.lua").read_text(encoding="utf-8"))[champion_id]


def veigar_with_champion_data():
    raw = raw_champion("Veigar")
    raw.champion_data = champion_data("Veigar")
    return build_champion(raw, ChampionJson(**fixture("veigar.ddragon.json")))


class TestWikiCrossCheck():

    def test_last_changed_is_our_patch_format(self):
        assert veigar_with_champion_data().last_changed == "16.7.1"  # wiki: V26.07


    def test_positions_are_the_clients(self):
        assert veigar_with_champion_data().positions == [Role.MID]  # wiki: client_positions {"Middle"}


    def test_no_champion_data_no_positions(self):
        assert build_champion(raw_champion("Veigar"), ChampionJson(**fixture("veigar.ddragon.json"))).positions == []


    def test_no_champion_data_no_last_change(self):
        assert build_champion(raw_champion("Veigar"), ChampionJson(**fixture("veigar.ddragon.json"))).last_changed is None


    def test_matching_champion_has_no_mismatches(self):
        assert wiki_mismatches(veigar_with_champion_data(), champion_data("Veigar")) == []


    def test_stats_are_compared_in_our_units(self):
        veigar = veigar_with_champion_data()
        veigar.hp_regen *= 5  # the wiki has per 5 seconds, we per second

        assert wiki_mismatches(veigar, champion_data("Veigar")) == ["hp_regen: wiki 1.3, CDragon 6.5"]


    def test_windup_from_the_cast_offset(self):
        veigar = veigar_with_champion_data()
        veigar.attack_windup = 0.3

        assert wiki_mismatches(veigar, champion_data("Veigar")) == ["attack_windup: wiki 0.190937, CDragon 0.3"]  # 0.3 - 0.109


    def test_range_and_adaptive_type(self):
        veigar = veigar_with_champion_data()
        veigar.range_type, veigar.adaptive_type = RangeType.MELEE, AdaptiveType.PHYSICAL

        assert wiki_mismatches(veigar, champion_data("Veigar")) == [
            "range_type: wiki Ranged, CDragon Melee", "adaptive_type: wiki Magic, CDragon physical"]


    def test_found_a_real_difference(self):
        # Vayne's attack speed ratio: 0.67 in CDragon, the wiki has her base attack speed 0.658 (as of 2026-11-24).
        stats = champion_stats(fixture("vayne.bin.json"))
        vayne = veigar_with_champion_data().copy(update=stats)

        assert wiki_mismatches(vayne, champion_data("Vayne")) == ["attackspeed_ratio: wiki 0.658, CDragon 0.67"]


    def test_without_champion_data_nothing_is_compared(self):
        assert wiki_mismatches(veigar_with_champion_data(), {}) == []


class TestMissingCooldowns():

    @pytest.fixture
    def veigar(self):
        veigar = build_champion(raw_champion("Veigar"), ChampionJson(**fixture("veigar.ddragon.json")))
        for slot in SLOTS:
            getattr(veigar, slot).values["cooldownTime"] = "by_rank(8, 7, 6, 5, 4)"
        return veigar


    def test_loaded_cooldowns_are_not_missing(self, veigar):
        assert missing_cooldowns(veigar) == []


    def test_zero_cooldown_on_the_default_is_missing(self, veigar):
        # Annie E: CDragon has no cooldown at all, the game sets 10 s by script
        veigar.e.values["cooldownTime"] = "0"
        assert missing_cooldowns(veigar) == ["e"]


    def test_a_hand_entered_cooldown_silences_it(self, veigar):
        veigar.e.values["cooldownTime"] = veigar.w.values["cooldownTime"] = "0"
        veigar.e.cooldown = "10"
        veigar.w.cooldown = "0"  # confirmed: no cooldown (Vayne W)
        assert missing_cooldowns(veigar) == []


class TestApplyLoaderPart():

    def test_overwrites_values_and_tooltips_only(self, load_champion, veigar_spells):
        veigar = load_champion("veigar")
        veigar.q.values = {"BaseDamage": "1"}
        rules_before = veigar.q.stages[0].rules
        w_cooldown = veigar.w.cooldown

        apply_loader_part(veigar, veigar_spells)

        assert veigar.q.values["BaseDamage"] == "by_rank(80, 120, 160, 200, 240)"
        assert veigar.q.tooltip == veigar_spells["q"].tooltip
        assert veigar.q.stages[0].rules == rules_before
        assert veigar.w.cooldown == w_cooldown


    def test_initial_structure_points_to_the_loaded_values(self, load_champion):
        ability = load_champion("veigar").q

        initial_structure(ability, {})

        assert (ability.cost, ability.cooldown) == ("mana", "cooldownTime")
        assert (ability.charges, ability.recharge) == ("0", "0")


    def test_initial_structure_points_to_loaded_charges(self, load_champion):
        ability = load_champion("veigar").q

        initial_structure(ability, {"maxAmmo": "2", "ammoRechargeTime": "by_rank(16, 14.5, 13, 11.5, 10)"})

        assert (ability.charges, ability.recharge) == ("maxAmmo", "ammoRechargeTime")


class TestDefaults():

    @staticmethod
    def wiki(cast_time: str) -> WikiTemplate:
        return WikiTemplate(title="Template:Data Test/Spell", revision_id=1,
                            text=f"{{{{Ability data\n|cast time    = {cast_time}\n|costtype     = Mana\n}}}}")


    @pytest.mark.parametrize("cast_time", [
        "none", "None", "false",
        "{{dv|{{tt|None|Immediately starts charging}}|{{tt|{{fd|0.15}}|Recast time}}}}",  # Briar E
        "{{tt|None|Initial cast/recast}}",  # Irelia E
    ])
    def test_the_wikis_none_wins(self, cast_time):
        assert default_cast_time({"mCastTime": 0.25}, self.wiki(cast_time)) == "0"


    def test_the_records_lock_beats_the_wikis_number(self):
        assert default_cast_time({"mCastTime": 0.5}, self.wiki("{{fd|0.6}}")) == "0.5"  # Aphelios R, measured


    @pytest.mark.parametrize("spell, cast_time, expected", [
        ({"flags": 4194308, "spellCastTime": 1.375}, "1", "1"),  # Lux R: the lock is LuxRMis'
        ({"spellCastTime": 0.0}, "{{tt|{{fd|0.2}}|Release}}", "0.2"),  # Pantheon Q
        ({"flags": 4}, "{{dv|{{tt|{{fd|0.25}}|Initial cast}}|{{tt|None|Recast}}}}", "0.25"),  # Annie R: the first cast's
    ])
    def test_the_wikis_number_fills_in_where_the_record_has_no_lock(self, spell, cast_time, expected):
        assert default_cast_time(spell, self.wiki(cast_time)) == expected


    @pytest.mark.parametrize("spell, expected", [
        ({"mCastTime": 0.3499999940395355, "spellCastTime": 0.25}, "0.35"),  # Aphelios' Calibrum Q, measured
        ({"spellCastTime": 0.3325}, "0.3325"),  # Poppy's PoppyQSpell
        ({}, "0.5"),  # Cho'Gath Q: the default the bin file leaves out
        ({"spellCastTime": -2.0}, "0"),  # Vladimir E
        ({"flags": 36, "spellCastTime": 0.25}, "0"),  # Riven Q: InstantCast, hits on its first frame
        ({"flags": 4, "mCastTime": 0.25, "spellCastTime": 0.25}, "0"),  # Jinx W: the lock is JinxWMissile's 0.6
    ])
    def test_cdragon_fills_in_where_the_wiki_has_no_number(self, spell, expected):
        assert default_cast_time(spell, self.wiki("{{pp|0.25 to 0.175 for 4|1;6;11;16|round=3}}")) == expected  # Akali Q
        assert default_cast_time(spell, None) == expected


    @pytest.mark.parametrize("resource_type, cost, expected", [
        (ResourceType.MANA, "by_rank(55, 65, 75)", CostResource.MANA), (ResourceType.ENERGY, "30", CostResource.ENERGY),
        (ResourceType.MANA, "0", CostResource.NONE), (ResourceType.FURY, "0", CostResource.NONE),
        (ResourceType.NONE, "0", CostResource.NONE),
    ])
    def test_the_cost_is_paid_with_the_champions_casting_resource(self, resource_type, cost, expected):
        assert default_cost_resource(resource_type, {"mana": cost}) == expected


class TestChampionStats():
    # The fixtures were filled from the wiki; their base stats are still current for these three.
    STATS = ["hp", "hp_per_lvl", "ad", "ad_per_lvl", "mana", "mana_per_lvl", "movementspeed", "armor", "armor_per_lvl", "mr",
             "mr_per_lvl", "attackrange", "hp_regen", "hp_regen_per_lvl", "mana_regen", "mana_regen_per_lvl", "attackspeed",
             "attackspeed_ratio", "attackspeed_per_lvl", "crit_damage", "attack_windup", "missile_speed", "range_type",
             "adaptive_type"]

    @pytest.mark.parametrize("champion", ["veigar", "darius", "riven"])
    def test_match_the_wiki(self, load_champion, champion):
        stats = champion_stats(fixture(f"{champion}.bin.json"))
        expected = load_champion(champion)

        for name in self.STATS:
            assert stats[name] == pytest.approx(getattr(expected, name), abs=1e-4), name


    def test_windup_from_cast_and_total_time(self):
        # Vladimir: 0.3 s of 1.52 s
        assert champion_stats(fixture("vladimir.bin.json"))["attack_windup"] == pytest.approx(0.19737, abs=1e-5)


    def test_gameplay_radius_or_the_default(self):
        # Riot leaves out the default 65 (Vladimir); Veigar is one of the small ones.
        assert champion_stats(fixture("veigar.bin.json"))["gameplay_radius"] == 55
        assert champion_stats(fixture("vladimir.bin.json"))["gameplay_radius"] == 65


    def test_missing_cast_offset_is_the_default_zero(self):
        # Riot leaves out default values: Alistar, Fiddlesticks and Volibear have no offset, the wiki says 0.
        cdragon = fixture("veigar.bin.json")
        cdragon["Characters/Veigar/CharacterRecords/Root"]["basicAttack"] = {}

        assert champion_stats(cdragon)["attack_windup"] == 0.3


    def test_missile_of_a_named_attack_in_other_case(self):
        # Fiddlesticks: record `Fiddlesticks`, attack named in `mAttackName` as `FiddleSticksBasicAttack`.
        cdragon = fixture("veigar.bin.json")
        cdragon["Characters/Veigar/CharacterRecords/Root"]["basicAttack"] = {"mAttackName": "VEIGARBasicAttack"}

        assert champion_stats(cdragon)["missile_speed"] == 1500


    def test_missile_speed_of_accelerating_and_instant_attacks(self):
        cdragon = fixture("veigar.bin.json")
        spell = next(r for r in cdragon.values() if isinstance(r, dict) and r.get("mScriptName") == "VeigarBasicAttack")["mSpell"]
        spell["mMissileSpec"]["movementComponent"] = {"mInitialSpeed": 2000.0, "mMaxSpeed": 3000.0, "mAcceleration": -15000.0}
        assert champion_stats(cdragon)["missile_speed"] == 2000  # Ivern

        del spell["mMissileSpec"]
        spell["missileSpeed"] = 1000.0
        assert champion_stats(cdragon)["missile_speed"] == 0  # Thresh: no missile, the old field is stale


    def test_form_champion_is_ranged_only_with_a_missile(self):
        # Jayce and Nidalee both list Ranged and Melee; Jayce's record is his hammer.
        nidalee = fixture("nidalee.bin.json")
        assert champion_stats(nidalee)["range_type"] == RangeType.RANGED

        attack = next(r for r in nidalee.values() if isinstance(r, dict) and r.get("mScriptName") == "NidaleeBasicAttack")
        del attack["mSpell"]["mMissileSpec"]
        assert champion_stats(nidalee)["range_type"] == RangeType.MELEE


    def test_ranged_champion_without_missile_stays_ranged(self):
        # Azir, Thresh, Senna, Vel'Koz, Zeri: ranged, but their attacks hit at once. Only form champions list both types.
        veigar = fixture("veigar.bin.json")
        attack = next(r for r in veigar.values() if isinstance(r, dict) and r.get("mScriptName") == "VeigarBasicAttack")
        del attack["mSpell"]["mMissileSpec"]

        stats = champion_stats(veigar)
        assert (stats["range_type"], stats["missile_speed"]) == (RangeType.RANGED, 0)


    def test_crit_damage_per_champion(self):
        # Ashe's crits deal no extra damage (1.0 in 16.21); everyone else has 2.0.
        cdragon = fixture("veigar.bin.json")
        cdragon["Characters/Veigar/CharacterRecords/Root"]["critDamageMultiplier"] = 1.0

        assert champion_stats(cdragon)["crit_damage"] == 1.0


    def test_windup_modifier_defaults_to_one(self):
        # The old loader divided it by 100 (fixtures: 0.01 and 0.005).
        assert champion_stats(fixture("veigar.bin.json"))["windup_modifier"] == 1.0
        assert champion_stats(fixture("darius.bin.json"))["windup_modifier"] == 0.5


class TestPetRecords():

    def test_the_loader_fetches_only_the_characters_pets_name(self, load_champion):
        annie = load_champion("annie")
        annie.r.pets[0].character = "annietibbers"
        annie.q.pets.append(Pet.parse_obj(annie.r.pets[0].dict() | {"name": "unnamed", "character": None}))

        assert pet_characters(annie) == {"annietibbers"}

    def test_a_pet_character_is_read_like_a_champion(self):
        raw = raw_champion("Veigar")
        raw.pets = {"annietibbers": fixture("annietibbers.bin.json")}

        tibbers = pet_records(raw)["annietibbers"]

        # The windup, range and movement speed are real (wiki); health and attack speed are placeholders.
        assert tibbers.attack_windup == pytest.approx(0.4)
        assert (tibbers.attackrange, tibbers.missile_speed, tibbers.movementspeed) == (150, 0, 350)
        assert (tibbers.hp, tibbers.hp_per_lvl, tibbers.attackspeed) == (850, 150, pytest.approx(1.736))


def test_raw_strings_are_filtered_like_the_loader_does():
    # The fixtures were cut from the 32 MB table with champion_strings; this keeps them in sync with it.
    darius = raw_champion("Darius")

    assert champion_strings(darius.strings, darius.cdragon) == darius.strings
    assert "spell_dariusq_tooltip" in darius.strings


def test_a_spell_without_icon_names_has_no_icon():
    raw = raw_champion("Veigar")
    record = next(record for record in raw.cdragon.values()
                  if isinstance(record, dict) and record.get("mScriptName") == "VeigarBalefulStrike")
    record["mSpell"]["mImgIconName"] = []

    assert spell_icons(raw)["q"] == ""


def level_up_record(*slots: list[list[dict]]) -> dict:
    """A character record whose SpellLevelUpInfoList holds these requirement lists per slot and rank."""
    info = [{"mRequirements": [{"mRequirements": rank} for rank in ranks]} for ranks in slots]
    return {"Root": {"__type": "CharacterRecord", "SpellLevelUpInfoList": {"List": info}}}


def needs_level(level: int | None) -> list[dict]:
    level_requirement = {"__type": "CharacterLevelRequirement"} | ({"mLevel": level} if level else {})
    return [{"__type": "HasSkillPointRequirement"}, level_requirement]


class TestRankLevels():

    def test_without_a_list_the_default_rules(self):
        levels = rank_levels(fixture("vayne.bin.json"), {"q": 5, "w": 5, "e": 5, "r": 3})

        assert levels == {"q": [1, 3, 5, 7, 9], "w": [1, 3, 5, 7, 9], "e": [1, 3, 5, 7, 9], "r": [6, 11, 16]}

    def test_the_list_overrides_the_default(self):
        # Nidalee learns her R at level 1; an empty requirement means no level requirement.
        assert rank_levels(fixture("nidalee.bin.json"), {"q": 5, "w": 5, "e": 5, "r": 4})["r"] == [1, 6, 11, 16]

    def test_udyrs_six_ranks_in_every_slot(self):
        udyr = [[]] + [needs_level(level) for level in (3, 5, 7, 9, 11)]

        levels = rank_levels(level_up_record(udyr, udyr, udyr, udyr), {"q": 6, "w": 6, "e": 6, "r": 6})

        assert levels["r"] == [1, 3, 5, 7, 9, 11]

    def test_a_level_requirement_without_a_level_is_level_1(self):
        # Hwei and Viego: only their buff requirement matters, and that one only in game.
        hwei = [needs_level(None) + [{"__type": "HasBuffRequirement"}], needs_level(3)]

        assert rank_levels(level_up_record(hwei, hwei, hwei, hwei), {"q": 2, "w": 2, "e": 2, "r": 2})["q"] == [1, 3]

    def test_ranks_the_list_misses_get_the_default(self):
        azir_q = [needs_level(2)]

        assert rank_levels(level_up_record(azir_q), {"q": 5, "w": 5, "e": 5, "r": 3})["q"] == [2, 3, 5, 7, 9]

    def test_a_new_champion_gets_them(self):
        champion = build_champion(raw_champion("Veigar", wiki=True), ChampionJson(**fixture("veigar.ddragon.json")))

        assert (champion.q.rank_levels, champion.r.rank_levels) == ([1, 3, 5, 7, 9], [6, 11, 16])


def test_a_tooltip_keeps_the_texts_it_includes():
    spells = loaded_spells(raw_champion("Darius"), VEIGAR_RANKS)

    assert "{{Spell_DariusR_Name}}" in spells["passive"].tooltip
    assert spells["passive"].tooltip_strings == {"spell_dariusr_name": "Noxian Guillotine"}
