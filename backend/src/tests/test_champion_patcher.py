import copy
from datetime import datetime

import pytest

from src.server.loader.cdragon import field_hash
from src.server.loader.champion_builder import SLOTS, champion_stats, loaded_spells, missiles, pet_records, slot_containers
from src.server.loader.champion_patcher import (_calculation_names, _note_lines, keep_earlier_changes,
                                                patch_champion, recorded_changes, spells_from_document, used_names)
from src.server.models.ability import ExtraAbility
from src.server.models.change import Change, patch_note
from src.server.models.enums import ChampionClass, ChangeSource, ResourceType, Role
from src.server.models.json_validation import ChampionJson
from src.server.models.pet import PetRecord
from src.server.models.rule import Buff
from src.tests.test_champion_builder import VEIGAR_RANKS, fixture, raw_champion


NEW_PATCH = "16.24.1"


def spell(cdragon: dict, script_name: str) -> dict:
    return next(record["mSpell"] for record in cdragon.values()
                if isinstance(record, dict) and record.get("mScriptName") == script_name)


def data_value(cdragon: dict, script_name: str, name: str) -> dict:
    return next(value for value in spell(cdragon, script_name)["DataValues"] if value["name"] == name)


@pytest.fixture
def old_raw():
    return raw_champion("Veigar")


@pytest.fixture
def new_raw(old_raw):
    raw = copy.deepcopy(old_raw)
    raw.patch = NEW_PATCH
    return raw


@pytest.fixture
def veigar(load_champion, old_raw):
    # In the database the old stats came from the old raw data; the fixture's were filled from the wiki.
    champion = load_champion("veigar").copy(update=champion_stats(old_raw.cdragon))
    for container in (champion, champion.passive, champion.q, champion.w, champion.e, champion.r):
        container.validated = True
    return champion


def patch(veigar, old_raw, new_raw, notes=None, old_spells=None):
    old_spells = old_spells or loaded_spells(old_raw, VEIGAR_RANKS)
    entry = ChampionJson(**fixture("veigar.ddragon.json"))
    return patch_champion(veigar, old_spells, new_raw, entry, notes or {})


def extra_ability(champion) -> ExtraAbility:
    return ExtraAbility(**champion.r.dict() | {"name": "Cougar Pounce", "validated": True}, key="pounce", rank_from="r")


def texts(container) -> list[str]:
    return [change.text for change in container.changes]


def damage_props(ability) -> list:
    return [action.props for stage in ability.stages for rule in stage.rules for action in rule.actions
            if "Damage" in str(getattr(action.props, "amount", ""))]


def hide_name(raw, script_name: str, name: str) -> str:
    """How the old patch looked while CommunityDragon only knew the name's hash."""
    hashed = f"{{{field_hash(name)}}}"
    data_value(raw.cdragon, script_name, name)["name"] = hashed
    for calculation in spell(raw.cdragon, script_name).get("mSpellCalculations", {}).values():
        for part in calculation.get("mFormulaParts", []):
            if part.get("mDataValue") == name:
                part["mDataValue"] = hashed
    return f"h_{field_hash(name)}"


class TestCopyForward():

    def test_unchanged_data_changes_nothing(self, veigar, old_raw, new_raw):
        result = patch(veigar, old_raw, new_raw)

        assert result.champion.patch == NEW_PATCH
        assert result.unvalidated == {}
        assert result.champion.validated
        assert not recorded_changes(result.champion)


    def test_hand_made_part_survives(self, veigar, old_raw, new_raw):
        champion = patch(veigar, old_raw, new_raw).champion

        assert champion.w.rules == veigar.w.rules
        assert champion.w.cooldown == veigar.w.cooldown


    def test_values_come_from_the_new_patch(self, veigar, old_raw, new_raw):
        champion = patch(veigar, old_raw, new_raw).champion

        assert champion.q.values == loaded_spells(new_raw, VEIGAR_RANKS)["q"].values.values


    def test_changes_hold_only_this_patch(self, veigar, old_raw, new_raw):
        veigar.q.changes = [Change(source=ChangeSource.PATCH_NOTES, text="from the last patch")]

        assert patch(veigar, old_raw, new_raw).champion.q.changes == []


HOTFIXED_AT = datetime(2026, 11, 22, 18, 0)


class TestHotfix():

    def test_keeps_the_lines_its_patch_brought(self, veigar, old_raw, new_raw):
        veigar.changes = [patch_note("Base health increased")]
        veigar.q.changes = [patch_note("Cooldown reduced")]
        data_value(new_raw.cdragon, "VeigarBalefulStrike", "BaseDamage")["values"][1] = 90

        champion = patch(veigar, old_raw, new_raw).champion
        keep_earlier_changes(champion, veigar, HOTFIXED_AT)

        assert texts(champion) == ["Base health increased"]
        assert texts(champion.q) == ["Cooldown reduced",
                                     "BaseDamage: by_rank(80, 120, 160, 200, 240) ⇒ by_rank(90, 120, 160, 200, 240)"]


    def test_a_line_seen_twice_is_kept_once(self, veigar, old_raw, new_raw):
        veigar.q.changes = [patch_note("Damage increased")]

        champion = patch(veigar, old_raw, new_raw, notes={"Baleful Strike": [patch_note("Damage increased")]}).champion
        keep_earlier_changes(champion, veigar, HOTFIXED_AT)

        assert texts(champion.q) == ["Damage increased"]


    def test_marks_only_the_new_lines_with_the_run(self, veigar, old_raw, new_raw):
        earlier_run = datetime(2026, 11, 21, 18, 0)
        veigar.q.changes = [patch_note("Cooldown reduced"), patch_note("Mana cost reduced").copy(
            update={"hotfix": earlier_run})]
        notes = {"Baleful Strike": [patch_note("Mana cost reduced"), patch_note("Range increased")]}

        champion = patch(veigar, old_raw, new_raw, notes=notes).champion
        keep_earlier_changes(champion, veigar, HOTFIXED_AT)

        assert [(change.text, change.hotfix) for change in champion.q.changes] == [
            ("Cooldown reduced", None), ("Mana cost reduced", earlier_run), ("Range increased", HOTFIXED_AT)]


    def test_recorded_changes_look_into_every_container(self, veigar):
        assert recorded_changes(veigar) == []
        veigar.e.changes = [patch_note("Radius increased")]
        assert recorded_changes(veigar) == [patch_note("Radius increased")]


class TestValidation():

    def test_only_numbers_stay_validated(self, veigar, old_raw, new_raw):
        data_value(new_raw.cdragon, "VeigarBalefulStrike", "BaseDamage")["values"][1] = 90

        champion = patch(veigar, old_raw, new_raw).champion

        assert champion.q.validated
        assert texts(champion.q) == ["BaseDamage: by_rank(80, 120, 160, 200, 240) ⇒ by_rank(90, 120, 160, 200, 240)"]
        assert champion.q.changes[0].source == ChangeSource.DATA


    def test_a_used_name_that_is_gone_unvalidates(self, veigar, old_raw, new_raw):
        # Veigar W's cooldown reads passive.DarkMatterCDRIncrement.
        data_value(new_raw.cdragon, "VeigarPassive", "DarkMatterCDRIncrement")["name"] = "Renamed"

        result = patch(veigar, old_raw, new_raw)

        assert not result.champion.w.validated
        assert "passive.DarkMatterCDRIncrement is gone" in result.unvalidated["Dark Matter"]
        assert "DarkMatterCDRIncrement: removed (was 0.1)" in texts(result.champion.passive)


    def test_a_new_missile_speed_is_a_line_only(self, veigar, old_raw, new_raw):
        veigar.missiles = missiles(old_raw.cdragon)
        veigar.r.stages[0].rules[0].missile = "VeigarR"
        spell(new_raw.cdragon, "VeigarR")["mMissileSpec"]["movementComponent"]["mMaxSpeed"] = 4500.0

        result = patch(veigar, old_raw, new_raw)

        assert result.champion.missiles["VeigarR"].max_speed == 4500
        assert "VeigarR max_speed: 4000 ⇒ 4500" in texts(result.champion)
        assert result.champion.r.validated


    def test_a_flown_missile_that_is_gone_unvalidates(self, veigar, old_raw, new_raw):
        veigar.missiles = missiles(old_raw.cdragon)
        veigar.r.stages[0].rules[0].missile = "VeigarR"
        del spell(new_raw.cdragon, "VeigarR")["mMissileSpec"]

        result = patch(veigar, old_raw, new_raw)

        assert not result.champion.r.validated
        assert "missile VeigarR is gone" in result.unvalidated[veigar.r.name]


    def test_a_new_name_unvalidates(self, veigar, old_raw, new_raw):
        spell(new_raw.cdragon, "VeigarEventHorizon")["DataValues"].append({"name": "NewMechanic", "values": [1] * 7})

        result = patch(veigar, old_raw, new_raw)

        assert result.unvalidated["Event Horizon"] == ["new values: NewMechanic"]
        assert not result.champion.validated


    def test_a_changed_tooltip_unvalidates(self, veigar, old_raw, new_raw):
        key = next(key for key in new_raw.strings if key.lower() == "spell_veigarbalefulstrike_tooltip")
        new_raw.strings[key] += " Now also stuns."

        result = patch(veigar, old_raw, new_raw)

        assert result.unvalidated["Baleful Strike"] == ["tooltip changed"]
        assert texts(result.champion.q) == ["Tooltip changed"]


    def test_a_restructured_calculation_used_by_name_follows(self, veigar, old_raw, new_raw):
        total = spell(new_raw.cdragon, "VeigarBalefulStrike")["mSpellCalculations"]["TotalDamage"]
        total["mFormulaParts"].append({"__type": "NumberCalculationPart", "mNumber": 10})

        champion = patch(veigar, old_raw, new_raw).champion

        assert champion.q.validated
        assert champion.q.values["TotalDamage"] == "BaseDamage + APRatio * ap + 10"
        assert texts(champion.q) == ["TotalDamage: BaseDamage + APRatio * ap ⇒ BaseDamage + APRatio * ap + 10"]


    def test_a_restructured_calculation_rebuilt_by_hand_unvalidates(self, veigar, old_raw, new_raw):
        for rule in (rule for stage in veigar.q.stages for rule in stage.rules):
            for action in rule.actions:
                if getattr(action.props, "amount", None) == "TotalDamage":
                    action.props.amount = "BaseDamage + APRatio * ap"
        total = spell(new_raw.cdragon, "VeigarBalefulStrike")["mSpellCalculations"]["TotalDamage"]
        total["mFormulaParts"].append({"__type": "NumberCalculationPart", "mNumber": 10})

        result = patch(veigar, old_raw, new_raw)

        assert result.unvalidated["Baleful Strike"] == ["TotalDamage changed its structure"]


    def test_a_used_calculation_the_translator_doesnt_know_unvalidates(self, veigar, old_raw, new_raw):
        total = spell(new_raw.cdragon, "VeigarBalefulStrike")["mSpellCalculations"]["TotalDamage"]
        total["mFormulaParts"].append({"__type": "SomethingNewCalculationPart"})

        result = patch(veigar, old_raw, new_raw)

        assert result.unvalidated["Baleful Strike"] == ["TotalDamage changed its structure"]
        assert texts(result.champion.q) == [
            "TotalDamage: BaseDamage + APRatio * ap ⇒ not translated: part type SomethingNewCalculationPart"]


    def test_named_in_the_patch_notes_only_unvalidates(self, veigar, old_raw, new_raw):
        result = patch(veigar, old_raw, new_raw, {"Baleful Strike": [patch_note("Now pierces")], "General": [patch_note("Splash art updated")]})

        assert result.unvalidated["Baleful Strike"] == ["named in the patch notes only"]
        assert result.champion.q.changes == [Change(source=ChangeSource.PATCH_NOTES, text="Now pierces")]
        assert texts(result.champion) == ["Splash art updated"]


    def test_an_extra_ability_is_backed_by_the_data_of_the_slot_it_ranks_with(self, veigar, old_raw, new_raw):
        # 16.21: Nidalee's Pounce damage changed in R's PounceDamage
        veigar.extra_abilities = [extra_ability(veigar)]
        data_value(new_raw.cdragon, "VeigarR", "BaseDamage")["values"][1] = 200

        result = patch(veigar, old_raw, new_raw, {"Cougar Pounce": [patch_note("Base damage reduced")]})

        assert result.champion.extra_abilities[0].validated
        assert texts(result.champion.extra_abilities[0]) == ["Base damage reduced"]


    def test_an_extra_ability_named_in_the_patch_notes_only_unvalidates(self, veigar, old_raw, new_raw):
        veigar.extra_abilities = [extra_ability(veigar)]
        data_value(new_raw.cdragon, "VeigarBalefulStrike", "BaseDamage")["values"][1] = 90

        result = patch(veigar, old_raw, new_raw, {"Cougar Pounce": [patch_note("Now pierces")]})

        assert result.unvalidated["Cougar Pounce"] == ["named in the patch notes only"]


    def test_a_part_that_is_another_abilitys_own_name_goes_there(self):
        notes = {"Takedown": [patch_note("Cooldown reduced")], "Javelin Toss": [patch_note("Range increased")]}
        owned = {"Javelin Toss", "Takedown"}

        assert _note_lines(notes, "Javelin Toss / Takedown", owned) == [patch_note("Range increased")]
        assert _note_lines(notes, "Takedown / Javelin Toss", owned) == [patch_note("Cooldown reduced")]


    def test_a_wiki_hotfix_is_backed_by_the_numbers_an_earlier_hotfix_run_recorded(self, veigar, old_raw):
        # Day 1: the build brought Q's new damage. Day 2: the wiki names it, but the build is the same, so no diff.
        same_build = copy.deepcopy(old_raw)
        same_build.patch = veigar.patch
        veigar.q.changes = [Change(source=ChangeSource.DATA, text="BaseDamage: 80 ⇒ 90", hotfix=HOTFIXED_AT)]

        result = patch(veigar, old_raw, same_build, {"Baleful Strike": [patch_note("Damage increased")]})

        assert result.champion.q.validated


    def test_numbers_the_patch_itself_brought_dont_back_a_later_wiki_hotfix(self, veigar, old_raw):
        same_build = copy.deepcopy(old_raw)
        same_build.patch = veigar.patch
        veigar.q.changes = [Change(source=ChangeSource.DATA, text="BaseDamage: 80 ⇒ 90")]

        result = patch(veigar, old_raw, same_build, {"Baleful Strike": [patch_note("Now pierces")]})

        assert result.unvalidated["Baleful Strike"] == ["named in the patch notes only"]


    def test_a_bar_splits_two_part_names_too(self):
        notes = {"Arc of Judgment": [patch_note("Damage increased")]}

        assert _note_lines(notes, "Arc of Judgment | Arc of Ruin") == [patch_note("Damage increased")]


    def test_two_part_abilities_match_either_name(self):
        # 26.21: Lee Sin's "Safeguard / Iron Will" appears as "Safeguard"
        notes = {"Safeguard": [patch_note("Cooldown increased")], "Iron Will": [patch_note("Bug fix")], "Tempest": [patch_note("Other")]}

        assert _note_lines(notes, "Safeguard / Iron Will") == [patch_note("Cooldown increased"), patch_note("Bug fix")]
        assert notes == {"Tempest": [patch_note("Other")]}


    def test_an_unvalidated_ability_stays_unvalidated(self, veigar, old_raw, new_raw):
        veigar.e.validated = False

        result = patch(veigar, old_raw, new_raw)

        assert not result.champion.e.validated
        assert not result.champion.validated


class TestRenames():

    def test_a_learned_name_is_a_rename(self, veigar, old_raw, new_raw):
        hashed = hide_name(old_raw, "VeigarBalefulStrike", "BaseDamage")

        result = patch(veigar, old_raw, new_raw)

        assert result.champion.q.validated
        assert texts(result.champion.q) == [f"{hashed}: renamed to BaseDamage"]


    def test_hand_made_formulas_follow_the_rename(self, veigar, old_raw, new_raw):
        hashed = hide_name(old_raw, "VeigarBalefulStrike", "BaseDamage")
        for props in damage_props(veigar.q):
            props.amount = f"{hashed} + APRatio * ap"

        result = patch(veigar, old_raw, new_raw)

        assert result.champion.q.validated
        assert {props.amount for props in damage_props(result.champion.q)} == {"BaseDamage + APRatio * ap"}


    def test_other_slots_follow_the_rename(self, veigar, old_raw, new_raw):
        hashed = hide_name(old_raw, "VeigarPassive", "DarkMatterCDRIncrement")
        veigar.w.cooldown = veigar.w.cooldown.replace("passive.DarkMatterCDRIncrement", f"passive.{hashed}")

        result = patch(veigar, old_raw, new_raw)

        assert result.champion.w.validated
        assert "passive.DarkMatterCDRIncrement * floor(" in result.champion.w.cooldown


    def test_a_learned_buff_name_is_a_rename(self, veigar, old_raw, new_raw):
        hashed = count_buff(old_raw, new_raw, "VeigarPhenomenalEvil")

        result = patch(veigar, old_raw, new_raw)

        assert result.champion.q.validated
        assert texts(result.champion.q) == [f"Buff {hashed}: renamed to VeigarPhenomenalEvil"]
        assert result.champion.q.values["TotalDamage"].endswith("+ stacks_VeigarPhenomenalEvil")


    def test_a_learned_buff_name_starting_with_a_digit_is_a_rename(self, veigar, old_raw, new_raw):
        # Like Hubris' buff `6697`, which formulas read as `stacks__6697`.
        hashed = count_buff(old_raw, new_raw, "4HitCounter")

        result = patch(veigar, old_raw, new_raw)

        assert texts(result.champion.q) == [f"Buff {hashed}: renamed to _4HitCounter"]


    def test_hand_made_buffs_follow_the_rename_in_every_slot(self, veigar, old_raw, new_raw):
        hashed = count_buff(old_raw, new_raw, "VeigarPhenomenalEvil")
        veigar.passive.buffs = [Buff(name=hashed)]
        for props in damage_props(veigar.q):
            props.amount = f"TotalDamage + target_stacks_{hashed} + elapsed_{hashed}"

        result = patch(veigar, old_raw, new_raw)

        assert [buff.name for buff in result.champion.passive.buffs] == ["VeigarPhenomenalEvil"]
        assert {props.amount for props in damage_props(result.champion.q)} == {
            "TotalDamage + target_stacks_VeigarPhenomenalEvil + elapsed_VeigarPhenomenalEvil"}


def count_buff(old_raw, new_raw, buff: str) -> str:
    """Veigar Q's TotalDamage counts the buff, which the old patch only knew as a hash."""
    for raw, name in ((old_raw, f"{{{field_hash(buff)}}}"), (new_raw, buff)):
        total = spell(raw.cdragon, "VeigarBalefulStrike")["mSpellCalculations"]["TotalDamage"]
        total["mFormulaParts"].append({"__type": "BuffCounterByCoefficientCalculationPart", "mBuffName": name,
                                       "mCoefficient": 1.0})
    return f"h_{field_hash(buff)}"


class TestStats():

    def test_stat_changes_are_lines_but_keep_validation(self, veigar, old_raw, new_raw):
        record = next(r for r in new_raw.cdragon.values() if isinstance(r, dict) and r.get("__type") == "CharacterRecord")
        record["baseHPModifiable"]["baseValue"] = veigar.hp + 20

        result = patch(veigar, old_raw, new_raw)

        assert result.champion.hp == veigar.hp + 20
        assert texts(result.champion) == [f"hp: {veigar.hp:g} ⇒ {veigar.hp + 20:g}"]
        assert result.champion.validated


    def test_pet_records_are_replaced_with_lines_only_for_known_ones(self, veigar, old_raw, new_raw):
        tibbers = fixture("annietibbers.bin.json")
        new_raw.pets = {"annietibbers": tibbers, "newpet": tibbers}
        old_record = pet_records(new_raw)["annietibbers"].copy(update={"attackspeed": 1.6})
        veigar.pet_records = {"annietibbers": old_record, "gonepet": old_record}

        result = patch(veigar, old_raw, new_raw)

        assert set(result.champion.pet_records) == {"annietibbers", "newpet"}
        assert result.champion.pet_records["annietibbers"].attackspeed == pytest.approx(1.736)
        assert texts(result.champion) == ["annietibbers attackspeed: 1.6 ⇒ 1.736"]
        assert result.champion.validated


@pytest.fixture
def nidalee_raw():
    return raw_champion("Nidalee")


@pytest.fixture
def nidalee(load_champion, nidalee_raw):
    champion = load_champion("nidalee").copy(update=champion_stats(nidalee_raw.cdragon))
    for _, container in slot_containers(champion):
        container.validated = True
    return champion


def patch_nidalee(nidalee, old_raw, new_raw, notes=None):
    ranks = {slot: getattr(nidalee, slot).maxrank for slot in SLOTS}
    entry = ChampionJson(**fixture("veigar.ddragon.json"))
    for ddragon_spell, slot in zip(entry.spells, SLOTS):
        ddragon_spell.maxrank = ranks[slot]
    return patch_champion(nidalee, loaded_spells(old_raw, ranks, nidalee.extra_abilities), new_raw, entry, notes or {})


class TestRankLevels():

    def test_new_rank_levels_are_a_line_but_keep_the_validation(self, nidalee, nidalee_raw):
        new_raw = copy.deepcopy(nidalee_raw)
        record = next(r for r in new_raw.cdragon.values() if isinstance(r, dict) and r.get("__type") == "CharacterRecord")
        record["SpellLevelUpInfoList"]["List"][3]["mRequirements"][0]["mRequirements"] = [
            {"__type": "CharacterLevelRequirement", "mLevel": 3}]

        result = patch_nidalee(nidalee, nidalee_raw, new_raw)

        assert result.champion.r.rank_levels == [3, 6, 11, 16]
        assert texts(result.champion.r) == ["Rank levels: 1/6/11/16 ⇒ 3/6/11/16"]
        assert result.champion.r.validated


class TestExtraSpells():

    def test_an_extra_abilitys_spell_is_diffed_like_a_slot(self, nidalee, nidalee_raw):
        new_raw = copy.deepcopy(nidalee_raw)
        spell(new_raw.cdragon, "Takedown")["Cooldown"]["values"] = [5.0] * 7

        result = patch_nidalee(nidalee, nidalee_raw, new_raw)

        takedown = result.champion.extra_abilities[0]
        assert (takedown.name, takedown.values["cooldownTime"]) == ("Takedown / Javelin Toss", "5")
        assert texts(takedown) == ["cooldownTime: 6 ⇒ 5"]
        assert takedown.validated


    def test_a_new_value_in_an_extra_abilitys_spell_unvalidates(self, nidalee, nidalee_raw):
        new_raw = copy.deepcopy(nidalee_raw)
        spell(new_raw.cdragon, "Takedown")["DataValues"].append({"name": "NewMechanic", "values": [1] * 7})

        result = patch_nidalee(nidalee, nidalee_raw, new_raw)

        assert result.unvalidated["Takedown / Javelin Toss"] == ["new values: NewMechanic"]


    def test_an_extra_abilitys_spell_that_is_gone_unvalidates(self, nidalee, nidalee_raw):
        new_raw = copy.deepcopy(nidalee_raw)
        next(record for record in new_raw.cdragon.values()
             if isinstance(record, dict) and record.get("mScriptName") == "Pounce")["mScriptName"] = "PounceNew"

        result = patch_nidalee(nidalee, nidalee_raw, new_raw)

        assert result.unvalidated["Pounce"] == ["spell Pounce is gone"]
        assert result.champion.extra_abilities[1].values == nidalee.extra_abilities[1].values


    def test_a_patch_note_on_the_cougar_form_is_its_own(self, nidalee, nidalee_raw):
        new_raw = copy.deepcopy(nidalee_raw)
        spell(new_raw.cdragon, "Takedown")["Cooldown"]["values"] = [5.0] * 7

        result = patch_nidalee(nidalee, nidalee_raw, new_raw, {"Takedown": [patch_note("Cooldown reduced")]})

        assert texts(result.champion.extra_abilities[0]) == ["cooldownTime: 6 ⇒ 5", "Cooldown reduced"]
        assert result.champion.extra_abilities[0].validated
        assert not result.champion.q.changes


    def test_without_old_raw_data_extra_abilities_compare_their_stored_values(self, nidalee):
        assert set(spells_from_document(nidalee)) == {"passive", "q", "w", "e", "r", "x1", "x2", "x3"}


def test_without_old_raw_data_the_stored_values_are_compared(veigar, old_raw, new_raw):
    veigar.q.values = loaded_spells(old_raw, VEIGAR_RANKS)["q"].values.values | {"BaseDamage": "by_rank(1, 2, 3, 4, 5)"}

    champion = patch(veigar, old_raw, new_raw, old_spells=spells_from_document(veigar)).champion

    assert "BaseDamage: by_rank(1, 2, 3, 4, 5) ⇒ by_rank(80, 120, 160, 200, 240)" in texts(champion.q)


def test_used_names_per_slot(veigar):
    used = used_names(veigar.w, "w")

    assert {"BaseCooldown", "TotalDamage"} <= used["w"]
    assert {"DarkMatterCDRIncrement", "PStacksPerDarkMatterCDR"} <= used["passive"]


def test_used_names_skip_texts(veigar):
    veigar.q.assumptions = ["BaseDamage is great"]
    veigar.q.rules = []

    assert "BaseDamage" not in used_names(veigar.q, "q").get("q", set())


def test_named_level_parts_reference_their_data_values():
    # Akali P in 16.23, the fields only known by hash.
    part = {"{91d404a5}": "Level1MS", "{bbd778a2}": "PerLevel", "__type": "{4ce08984}",
            "{9823b29a}": [{"level": 6, "{ae9b464d}": "Bonus", "{b0d8b2ac}": "PerLevel", "__type": "{0333530c}"}]}

    assert _calculation_names({"mFormulaParts": [part]}, set()) == {"Level1MS", "PerLevel", "Bonus"}


def test_without_old_raw_data_untranslated_values_are_not_new(veigar, old_raw, new_raw):
    # The document only holds translated values, so an untranslated one was there before too.
    old_q = loaded_spells(old_raw, VEIGAR_RANKS)["q"]
    veigar.q.values = {name: formula for name, formula in old_q.values.values.items() if name != "TotalDamage"}
    veigar.q.tooltip = old_q.tooltip
    total = spell(new_raw.cdragon, "VeigarBalefulStrike")["mSpellCalculations"]["TotalDamage"]
    total["mFormulaParts"].append({"__type": "SomethingNewCalculationPart"})

    result = patch(veigar, old_raw, new_raw, old_spells=spells_from_document(veigar))

    assert result.champion.q.validated
    assert texts(result.champion.q) == []


def test_data_dragons_name_and_resource_reach_the_champion(veigar, old_raw, new_raw):
    entry = ChampionJson(**fixture("veigar.ddragon.json") | {"name": "Veigar the Tiny", "partype": "Energy"})

    champion = patch_champion(veigar, loaded_spells(old_raw, VEIGAR_RANKS), new_raw, entry, {}).champion

    assert (champion.name, champion.resource_type) == ("Veigar the Tiny", ResourceType.ENERGY)
    assert {"name: Veigar ⇒ Veigar the Tiny", "resource_type: Mana ⇒ Energy"} <= set(texts(champion))


class TestFilterFields():

    def test_come_from_the_new_patch_without_a_line(self, veigar, old_raw, new_raw):
        veigar.positions, veigar.classes = [Role.TOP], [ChampionClass.TANK]
        new_raw.champion_data = {"client_positions": ["Middle", "Support"]}

        champion = patch(veigar, old_raw, new_raw).champion

        assert (champion.positions, champion.classes) == ([Role.MID, Role.SUPPORT], [ChampionClass.MAGE])
        assert not [text for text in texts(champion) if "positions" in text or "classes" in text]


    def test_positions_stay_when_the_wiki_module_didnt_load(self, veigar, old_raw, new_raw):
        veigar.positions = [Role.MID]

        assert patch(veigar, old_raw, new_raw).champion.positions == [Role.MID]


def test_conditional_calculations_reference_both_sides():
    conditional = {"__type": "GameCalculationConditional", "mConditionalGameCalculation": "EmpoweredDamage",
                   "mDefaultGameCalculation": "NormalDamage"}

    assert _calculation_names(conditional, {"EmpoweredDamage", "NormalDamage"}) == {"EmpoweredDamage", "NormalDamage"}


def test_references_resolve_to_the_spells_own_value_names():
    # Riot refers by the hash of the lowercased name: a bare hash, or Fiora's BADRatio for her bADRatio.
    parts = [{"mDataValue": f"{{{field_hash('basedamage')}}}"}, {"mDataValue": "BADRatio"}]

    assert _calculation_names({"mFormulaParts": parts}, {"BaseDamage", "bADRatio"}) == {"BaseDamage", "bADRatio"}
