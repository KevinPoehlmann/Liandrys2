"""Builds a summoner spell from its raw data and carries it into a new patch. A summoner spell is one spell, so the
champion patcher's diff and validation table apply as they are, with a single slot."""
import math
import re
from dataclasses import dataclass, field

from src.server.loader.cdragon import SpellValues, item_values, spell_values
from src.server.loader.champion_builder import LoadedSpell, initial_structure, loaded_spell
from src.server.loader.champion_patcher import (buff_renames, data_changes, rename_hand_made, spell_diff,
                                                unvalidating_reasons, used_names)
from src.server.models.ability import Ability
from src.server.models.change import Change
from src.server.models.enums import Map
from src.server.models.json_validation import SummonerspellJson
from src.server.models.raw_source import RawSource
from src.server.models.summonerspell import NewSummonerspell, RawSummonerspell


SLOT = "spell"  # bare names in a summoner spell's formulas belong to its one spell
RIFT_MODE = "CLASSIC"
# Data Dragon names maps by id (items) and by game mode (summoner spells).
GAME_MAPS = {
    "11": Map.SR, "CLASSIC": Map.SR, "12": Map.HA, "ARAM": Map.HA, "21": Map.NB, "22": Map.TFT,
    "30": Map.AR, "CHERRY": Map.AR, "33": Map.SW, "35": Map.BR, "BRAWL": Map.BR, "SWIFTPLAY": Map.SP,
}
SMITE = "SummonerSmite"
# Data Dragon lists only Smite. Its upgrades are CommunityDragon records without numbers of their own: they read Smite's
# (@spell.SummonerSmite:SecondPVPDamage@), Primal Smite also its pet's. Script name -> the wiki's name (Module:SpellData).
SMITE_UPGRADES = {
    "S5_SummonerSmitePlayerGanker": "Unleashed Smite",
    "SummonerSmiteAvatarOffensive": "Primal Smite",
    "SummonerSmiteAvatarUtility": "Primal Smite",
    "SummonerSmiteAvatarDefensive": "Primal Smite",
}
# CDragon ties Primal Smite to its pet only through the icon: SummonerSmiteAvatarOffensive's is `1101_Smite.dds`.
PET_SMITE_ICON = re.compile(r"(?:^|/)(\d+)_smite\.dds$", re.IGNORECASE)
# Module:SpellData's fields and the value they should match.
WIKI_FIELDS = {"cooldown": "cooldownTime", "charges": "maxAmmo", "recharge": "ammoRechargeTime"}


@dataclass
class PatchedSummonerspell:
    summonerspell: NewSummonerspell
    unvalidated: list[str] = field(default_factory=list)  # why it lost its validation


def rift_spells(spells: list[SummonerspellJson]) -> list[SummonerspellJson]:
    """V1 covers Summoner's Rift; other modes' spells (Clarity, Mark, Swiftplay's _Jade copies) are left out. Smite's
    upgrades come as copies of its entry, so they load, patch and count like the others."""
    rift = [spell for spell in spells if RIFT_MODE in spell.modes]
    smite = next((spell for spell in rift if spell.id_ == SMITE), None)
    return rift + ([smite.copy(update={"id_": key, "name": name}) for key, name in SMITE_UPGRADES.items()]
                   if smite else [])


def smite_pet(record: dict) -> str | None:
    icon = record.get("mSpell", {}).get("mImgIconName", [""])[0]
    match = PET_SMITE_ICON.search(icon)
    return match.group(1) if match else None


def build_summonerspell(raw: RawSummonerspell, entry: SummonerspellJson) -> NewSummonerspell:
    spell = summoner_spell(raw)
    ability = Ability(name=spell.name or entry.name)
    initial_structure(ability, spell.values.values)
    ability.cost = "0"  # summoner spells cost nothing
    summonerspell = NewSummonerspell(key=raw.key, name=entry.name, patch=raw.patch, ability=ability,
                                     maps=maps(entry.modes), image=entry.image)
    apply_loader_part(summonerspell, spell, raw)
    return summonerspell


def summoner_spell(raw: RawSummonerspell) -> LoadedSpell:
    """An upgrade's own values first, then its base spell's and its pet's: it reads them, and their changes are its."""
    strings = {key.lower(): text for key, text in raw.strings.items()}
    spell = loaded_spell(raw.cdragon, 0, strings, raw.wiki)
    borrowed = ([spell_values(raw.base["mSpell"], 0)] if raw.base else []) + ([item_values(raw.pet)] if raw.pet else [])
    for values in borrowed:
        spell.values = SpellValues(values=values.values | spell.values.values,
                                   unsupported=values.unsupported | spell.values.unsupported,
                                   calculations=values.calculations | spell.values.calculations)
    return spell


def summonerspell_sources(raw: RawSummonerspell) -> dict[str, RawSource]:
    return {"ability": RawSource(record=raw.cdragon, wiki_data=raw.spell_data, wiki=[raw.wiki] if raw.wiki else [])}


def maps(modes: list[str]) -> list[Map]:
    # Most modes are events we don't model (URF, ULTBOOK, ...).
    return list(dict.fromkeys(GAME_MAPS[mode.upper()] for mode in modes if mode.upper() in GAME_MAPS))


def apply_loader_part(summonerspell: NewSummonerspell, spell: LoadedSpell, raw: RawSummonerspell) -> None:
    summonerspell.upgrade_of = SMITE if raw.key in SMITE_UPGRADES else None
    summonerspell.pet = smite_pet(raw.cdragon)
    summonerspell.ability.values = spell.values.values
    summonerspell.ability.tooltip, summonerspell.ability.tooltip_strings = spell.tooltip, spell.tooltip_strings


def wiki_mismatches(summonerspell: NewSummonerspell, spell_data: dict) -> list[str]:
    """Where our CDragon numbers differ from the wiki. Only logged, like the champions' cross-check."""
    mismatches = []
    for wiki_field, name in WIKI_FIELDS.items():
        wiki, ours = _number(spell_data.get(wiki_field)), _number(summonerspell.ability.values.get(name))
        if wiki is not None and ours is not None and not math.isclose(wiki, ours, abs_tol=1e-3):
            mismatches.append(f"{name}: wiki {wiki:g}, CDragon {ours:g}")
    return mismatches


def _number(value) -> float | None:
    # Wiki fields are often text ("15 ({{sti|cd|reduced}} ...)"), values formulas; only plain numbers compare.
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def patch_summonerspell(old: NewSummonerspell, old_spell: LoadedSpell, raw: RawSummonerspell,
                        entry: SummonerspellJson, notes: list[Change]) -> PatchedSummonerspell:
    """The hand-made part stays, the loader part is replaced, and the diff decides the validation (ROADMAP table)."""
    summonerspell = NewSummonerspell.parse_obj(old.dict(exclude={"id"}))
    summonerspell.patch, summonerspell.name, summonerspell.maps = raw.patch, entry.name, maps(entry.modes)
    new_spell = summoner_spell(raw)
    diff = spell_diff(old_spell, new_spell)
    ability = summonerspell.ability
    ability.name = new_spell.name or ability.name
    if diff.renamed or diff.renamed_buffs:
        rename_hand_made(ability, SLOT, {SLOT: diff.renamed}, buff_renames(diff.renamed_buffs))

    reasons = unvalidating_reasons(SLOT, used_names(ability, SLOT), {SLOT: diff})
    if notes and not diff.lines:
        reasons.append("named in the patch notes only")
    summonerspell.changes = data_changes(diff.lines) + notes
    apply_loader_part(summonerspell, new_spell, raw)
    unvalidated = reasons if ability.validated else []
    ability.validated = ability.validated and not reasons
    summonerspell.refresh_validated()
    return PatchedSummonerspell(summonerspell, unvalidated)


def spell_from_document(summonerspell: NewSummonerspell) -> LoadedSpell:
    """The fallback when the old patch has no raw data: only the stored values, so structure changes stay unseen."""
    ability = summonerspell.ability
    return LoadedSpell(script_name="", name=ability.name, tooltip=ability.tooltip, tooltip_strings=ability.tooltip_strings,
                       values=SpellValues(values=dict(ability.values)), wiki=None, from_document=True)
