"""Carries a champion into a new patch: the hand-made part stays, the loader part is replaced, and the diff of
CommunityDragon's data decides per ability whether it stays validated (ROADMAP, Phase 3: automatic patching)."""
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Iterator

from pydantic import BaseModel

from src.server.loader.cdragon import (NAMED_BREAKPOINT, NAMED_BREAKPOINTS, NAMED_INTERPOLATION, NAMED_LINEAR,
                                       SpellValues, field_hash, name_hash, riot_name, value_name)
from src.server.loader.champion_builder import (NAME_PARTS, SLOTS, LoadedSpell, apply_loader_part, champion_classes,
                                                champion_stats, last_changed_patch, loaded_spells, missiles, own_name,
                                                pet_records, positions, rank_levels, slot_containers)
from src.server.models.ability import Ability, ExtraAbility
from src.server.models.change import Change, with_hotfix_lines
from src.server.models.champion import NewChampion, RawChampion
from src.server.models.enums import ChangeSource, ResourceType
from src.server.models.json_validation import ChampionJson
from src.server.models.missile import missiles_named
from src.server.models.passive import Passive
from src.server.simulation.formula import BUFF_PREFIXES, OWNER_PREFIX, SLOT_PREFIXES, TARGET_PREFIX


LOADED_SLOTS = ("passive",) + SLOTS
# Fields that are text, loader-owned or bookkeeping; everything else is hand-made and may hold formulas.
NOT_HAND_MADE = {"name", "assumptions", "values", "tooltip", "tooltip_strings", "dash_hint", "raw_stats", "changes",
                 "validated", "image", "maxrank", "key", "rank_from", "icon", "spell"}
NAME = re.compile(r"\b(?:([a-z]\w*)\.)?([A-Za-z_]\w*)\b")
BUFF_COUNTER = re.compile(rf"\b(?:{'|'.join(BUFF_PREFIXES)})(\w+)")
# Fields that name another value of the same spell, by hash because some are only known as hashes ({91d404a5}).
CALCULATION_REFERENCES = {field_hash(name) for name in (
    "mDataValue", "mModifiedGameCalculation", "mConditionalGameCalculation", "mDefaultGameCalculation",
    "mSpellCalculationKey", *NAMED_INTERPOLATION.values(), *NAMED_LINEAR.values(), *NAMED_BREAKPOINTS.values(),
    *NAMED_BREAKPOINT.values())}
HASHED_VALUE = re.compile(r"^h_([0-9a-f]{8})$")


@dataclass
class SpellDiff:
    lines: list[str] = field(default_factory=list)
    added: set[str] = field(default_factory=set)
    removed: set[str] = field(default_factory=set)
    reshaped: set[str] = field(default_factory=set)  # calculations whose structure changed, not just their numbers
    renamed: dict[str, str] = field(default_factory=dict)  # h_<hash> -> the name CDragon learned for it
    renamed_buffs: dict[str, str] = field(default_factory=dict)  # the same for buffs the formulas count
    tooltip_changed: bool = False
    old: SpellValues = field(default_factory=SpellValues)
    new: SpellValues = field(default_factory=SpellValues)


@dataclass
class PatchedChampion:
    champion: NewChampion
    unvalidated: dict[str, list[str]]  # container name -> why it lost its validation


def recorded_changes(champion: NewChampion) -> list[Change]:
    return champion.changes + [change for _, container in slot_containers(champion) for change in container.changes]


def keep_earlier_changes(champion: NewChampion, earlier: NewChampion, hotfixed_at: datetime) -> None:
    """A hotfix adds its lines to the ones its patch already brought."""
    champion.changes = with_hotfix_lines(earlier.changes, champion.changes, hotfixed_at)
    before = dict(slot_containers(earlier))
    for slot, container in slot_containers(champion):
        if slot in before:
            container.changes = with_hotfix_lines(before[slot].changes, container.changes, hotfixed_at)


def patch_champion(old: NewChampion, old_spells: dict[str, LoadedSpell], raw: RawChampion, entry: ChampionJson,
                   patch_notes: dict[str, list[Change]]) -> PatchedChampion:
    """`patch_notes` are this champion's patch note changes per ability name; lines under other headings belong to the champion."""
    champion = NewChampion.parse_obj(old.dict(exclude={"id"}))
    # A hotfix compares within its patch: lines an earlier run of it recorded are already known.
    hotfixed = dict(slot_containers(old)) if old.patch == raw.patch else {}
    champion.patch = raw.patch
    champion.last_changed = last_changed_patch(raw.champion_data) or old.last_changed
    champion.positions = positions(raw.champion_data) or old.positions  # empty: Module:ChampionData didn't load
    champion.classes = champion_classes(raw.cdragon)
    max_ranks = {slot: spell.maxrank for slot, spell in zip(SLOTS, entry.spells)}
    new_spells = loaded_spells(raw, max_ranks, champion.extra_abilities)
    levels = rank_levels(raw.cdragon, max_ranks)
    diffs = {slot: spell_diff(old_spells[slot], spell) for slot, spell in new_spells.items() if slot in old_spells}
    renames = {slot: diff.renamed for slot, diff in diffs.items() if diff.renamed}
    # Buffs belong to the champion, not a slot: Q's values may count a buff the passive applies.
    buffs = buff_renames({old: new for diff in diffs.values() for old, new in diff.renamed_buffs.items()})

    notes = dict(patch_notes)
    owned = {own_name(container.name) for _, container in slot_containers(champion)}
    owned |= {own_name(spell.name) for spell in new_spells.values() if spell.name}
    unvalidated = {}
    champion.changes = data_changes(_list_lines(champion, entry) + _stat_lines(champion, champion_stats(raw.cdragon))
                                    + _pet_lines(champion, raw) + _missile_lines(champion, raw))
    for slot, container in slot_containers(champion):
        diff = diffs.get(slot, SpellDiff())
        lines = _note_lines(notes, container.name, owned)
        if slot in new_spells:
            container.name = new_spells[slot].name or container.name
            lines += _note_lines(notes, container.name, owned)
        if slot in max_ranks:
            _set_max_rank(container, max_ranks[slot], diff)
            _set_rank_levels(container, levels[slot], diff)
        container.changes = data_changes(diff.lines) + lines
        if renames or buffs:
            rename_hand_made(container, slot, renames, buffs)
        reasons = unvalidating_reasons(slot, used_names(container, slot), diffs)
        reasons += [f"missile {name} is gone" for name in sorted(missiles_named(container) - set(champion.missiles))]
        if isinstance(container, ExtraAbility) and container.spell and slot not in new_spells:
            reasons.append(f"spell {container.spell} is gone")
        if lines and not _data_lines_behind(slot, container, diffs, hotfixed):
            reasons.append("named in the patch notes only")
        if container.validated and reasons:
            container.validated = False
            unvalidated[container.name] = reasons

    champion.changes += [line for lines in notes.values() for line in lines]
    apply_loader_part(champion, new_spells)
    champion.refresh_validated()
    return PatchedChampion(champion, unvalidated)


def _data_lines_behind(slot: str, container: Ability | Passive, diffs: dict[str, SpellDiff],
                       hotfixed: dict[str, Ability | Passive]) -> list[str]:
    """This run's data lines, plus those an earlier hotfix run of the same patch recorded: a wiki hotfix often comes a
    day after the build that brought its numbers. An extra ability's damage lives in the spell it ranks with
    (Nidalee's Pounce damage is R's PounceDamage), its cooldown in its own."""
    slots = [slot] + ([container.rank_from.value] if isinstance(container, ExtraAbility) else [])
    lines = [line for key in slots for line in diffs.get(key, SpellDiff()).lines]
    return lines + [change.text for key in slots if key in hotfixed for change in hotfixed[key].changes
                    if change.source == ChangeSource.DATA and change.hotfix]


def _note_lines(notes: dict[str, list[Change]], name: str, owned: set[str] = frozenset()) -> list[Change]:
    """Two-part abilities ("Safeguard / Iron Will") appear in the patch notes under either part, unless the second
    part is another container's own name (Nidalee Q "Javelin Toss / Takedown" and her cougar Q "Takedown")."""
    parts = [part.strip() for part in NAME_PARTS.split(name)]
    names = [name] + (parts[:1] + [part for part in parts[1:] if part not in owned] if len(parts) > 1 else [])
    return [line for alias in names for line in notes.pop(alias, [])]


def spells_from_document(champion: NewChampion) -> dict[str, LoadedSpell]:
    """The fallback when the old patch has no raw data: only the stored values, so structure changes stay unseen."""
    return {slot: LoadedSpell(script_name="", name=container.name, tooltip=container.tooltip,
                              tooltip_strings=container.tooltip_strings,
                              values=SpellValues(values=dict(container.values)), wiki=None, from_document=True)
            for slot, container in slot_containers(champion)
            if slot in LOADED_SLOTS or getattr(container, "spell", None)}


def spell_diff(old: LoadedSpell, new: LoadedSpell) -> SpellDiff:
    renamed = _renames(_names(old.values), _names(new.values))
    renamed_buffs = _renames(_buffs(old.values), _buffs(new.values))
    diff = SpellDiff(old=_with_renames(old.values, renamed, renamed_buffs), new=new.values, renamed=renamed,
                     renamed_buffs=renamed_buffs)
    diff.lines = [f"{hashed}: renamed to {name}" for hashed, name in sorted(renamed.items())]
    diff.lines += [f"Buff {hashed}: renamed to {name}" for hashed, name in sorted(renamed_buffs.items())]
    old_names, new_names = _names(diff.old), _names(diff.new)
    if old.from_document:  # the document holds no untranslated names, so they can't count as new
        new_names -= diff.new.unsupported.keys() - old_names
    diff.added, diff.removed = new_names - old_names, old_names - new_names
    diff.reshaped = {name for name in old_names & new_names
                     if name in diff.old.calculations and name in diff.new.calculations
                     and _shape(diff.old.calculations[name]) != _shape(diff.new.calculations[name])}
    for name in sorted(old_names | new_names):
        before, after = _shown(diff.old, name), _shown(diff.new, name)
        if name in diff.added:
            diff.lines.append(f"{name}: new ({after})")
        elif name in diff.removed:
            diff.lines.append(f"{name}: removed (was {before})")
        elif before != after:
            diff.lines.append(f"{name}: {before} ⇒ {after}")
        elif name in diff.reshaped:  # e.g. an untranslated calculation whose parts changed
            diff.lines.append(f"{name}: calculation changed ({after})")
    diff.tooltip_changed = old.tooltip != new.tooltip
    if diff.tooltip_changed:
        diff.lines.append("Tooltip changed")
    return diff


def unvalidating_reasons(own_slot: str, used: dict[str, set[str]], diffs: dict[str, SpellDiff]) -> list[str]:
    """The rows of the ROADMAP's table that make a container unvalidated. Only numbers changing never does."""
    reasons = []
    if own := diffs.get(own_slot):
        if own.added:
            reasons.append(f"new values: {', '.join(sorted(own.added))}")
        if own.tooltip_changed:
            reasons.append("tooltip changed")
    for slot, names in used.items():
        diff = diffs.get(slot)
        if not diff:
            continue
        prefix = "" if slot == own_slot else f"{slot}."
        reasons += [f"{prefix}{name} is gone" for name in sorted(names & diff.removed)]
        reasons += [f"{prefix}{name} changed its structure" for name in sorted(diff.reshaped)
                    if _breaks_rules(name, names, diff)]
    return reasons


def _renames(old_names: set[str], new_names: set[str]) -> dict[str, str]:
    # CDragon learned a name it only knew as a hash: the new name hashes to the old h_<hash>.
    by_hash = {f"h_{field_hash(riot_name(name))}": name for name in new_names - old_names}
    return {name: by_hash[name] for name in old_names - new_names if name in by_hash}


def _buffs(values: SpellValues) -> set[str]:
    return {match[1] for formula in values.values.values() for match in BUFF_COUNTER.finditer(formula)}


def buff_renames(renamed: dict[str, str]) -> dict[str, str]:
    """Every word that names a renamed buff: the buff itself (`Buff.name`, `ApplyBuff.buff`) and the formula
    variables that read it, also on the target or owner."""
    return renamed | {f"{owner}{kind}{old}": f"{owner}{kind}{new}" for old, new in renamed.items()
                      for owner in ("", TARGET_PREFIX, OWNER_PREFIX) for kind in BUFF_PREFIXES}


def _with_renames(values: SpellValues, renamed: dict[str, str], renamed_buffs: dict[str, str]) -> SpellValues:
    if not renamed and not renamed_buffs:
        return values
    renames, buffs = {None: renamed}, buff_renames(renamed_buffs)
    return SpellValues(values={renamed.get(name, name): rename_names(formula, renames, buffs=buffs)
                               for name, formula in values.values.items()},
                       unsupported={renamed.get(name, name): why for name, why in values.unsupported.items()},
                       calculations={renamed.get(name, name): calc for name, calc in values.calculations.items()})


def rename_names(text: str, renames: dict[str | None, dict[str, str]], own_slot: str | None = None,
                 buffs: dict[str, str] | None = None) -> str:
    """Renames the value names in a formula: a bare name belongs to `own_slot`, `q.X` to Q. `buffs` (from
    `buff_renames`) hold for every slot."""
    def rename(match: re.Match) -> str:
        prefix, name = match[1], match[2]
        if prefix and prefix not in SLOT_PREFIXES:
            return match[0]
        new = renames.get(prefix or own_slot, {}).get(name, name)
        if prefix:
            return f"{prefix}.{new}"
        return (buffs or {}).get(new, new)
    return NAME.sub(rename, text)


def rename_hand_made(container: Ability | Passive, slot: str, renames: dict[str, dict[str, str]],
                      buffs: dict[str, str]) -> None:
    for name in container.__fields__.keys() - NOT_HAND_MADE:
        _set_if_changed(container, name, _renamed(getattr(container, name), slot, renames, buffs))


def _renamed(value, slot: str, renames: dict[str, dict[str, str]], buffs: dict[str, str]):
    if isinstance(value, Enum):  # str enums are strings too, but never formulas
        return value
    if isinstance(value, str):
        return rename_names(value, renames, slot, buffs)
    if isinstance(value, list):
        return [_renamed(item, slot, renames, buffs) for item in value]
    if isinstance(value, dict):
        return {key: _renamed(item, slot, renames, buffs) for key, item in value.items()}
    if isinstance(value, BaseModel):
        for name in value.__fields__:
            _set_if_changed(value, name, _renamed(getattr(value, name), slot, renames, buffs))
    return value


def _set_if_changed(model: BaseModel, name: str, value) -> None:
    if getattr(model, name) != value:
        setattr(model, name, value)


def _breaks_rules(name: str, used: set[str], diff: SpellDiff) -> bool:
    # A rule that uses the calculation by name follows it, if the translator understood it. A rule that rebuilt it
    # from its parts by hand doesn't.
    if name in used:
        return name in diff.new.unsupported
    names = _names(diff.old) | _names(diff.new)
    parts = (_calculation_names(diff.old.calculations[name], names)
             | _calculation_names(diff.new.calculations[name], names))
    return bool(parts & used)


def used_names(container: Ability | Passive, own_slot: str) -> dict[str, set[str]]:
    """Every name the hand-made formulas mention, per slot: a bare name is the container's own, `q.X` is Q's.
    Words that aren't value names (enum texts, buff names) don't matter, they never match a diff."""
    used = defaultdict(set)
    for text in _strings(container.dict(exclude=NOT_HAND_MADE)):
        for prefix, name in NAME.findall(text):
            if prefix in SLOT_PREFIXES:
                used[prefix].add(name)
            else:
                used[own_slot].update(filter(None, (prefix, name)))
    return dict(used)


def _strings(value) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _names(values: SpellValues) -> set[str]:
    return set(values.values) | set(values.unsupported)


def _shown(values: SpellValues, name: str) -> str:
    if name in values.values:
        return values.values[name]
    return f"not translated: {values.unsupported.get(name, '')}"


def _shape(value):
    """The calculation without its numbers: equal shapes mean only numbers changed. Names and fields count by their
    hash, so a name CDragon just learned ({6a1a62e9} ⇒ PercentDamage) doesn't change the shape either."""
    if isinstance(value, str):
        return name_hash(value)
    if isinstance(value, bool) or not isinstance(value, (int, float, dict, list)):
        return value
    if isinstance(value, dict):
        return {name_hash(key): _shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_shape(item) for item in value]
    return None


def _calculation_names(calculation, names: set[str]) -> set[str]:
    """The spell's value names a calculation refers to. Riot refers by the hash of the lowercased name, so the
    reference may be a hash ({91d404a5}) or spelled otherwise (Fiora's BADRatio for her bADRatio)."""
    if isinstance(calculation, dict):
        found = set().union(*(_reference(value, names) for key, value in calculation.items()
                              if name_hash(key) in CALCULATION_REFERENCES and isinstance(value, str)))
        return found.union(*(_calculation_names(value, names) for value in calculation.values()))
    if isinstance(calculation, list):
        return set().union(*(_calculation_names(item, names) for item in calculation))
    return set()


def _reference(riot_reference: str, names: set[str]) -> set[str]:
    if (exact := value_name(riot_reference)) in names:
        return {exact}
    return {name for name in names if _value_hash(name) == name_hash(riot_reference)} or {exact} - {None}


def _value_hash(name: str) -> str:
    return hashed[1] if (hashed := HASHED_VALUE.match(name)) else field_hash(riot_name(name))


def _list_lines(champion: NewChampion, entry: ChampionJson) -> list[str]:
    """Data Dragon's list data, which only a new name or resource changes (the resume finds a champion by name)."""
    return _stat_lines(champion, {"name": entry.name, "key": entry.key,
                                  "resource_type": ResourceType(entry.partype or ResourceType.NONE)})


def _set_max_rank(ability, max_rank: int, diff: SpellDiff) -> None:
    if ability.maxrank != max_rank:
        diff.lines.append(f"Max rank: {ability.maxrank} ⇒ {max_rank}")
        ability.maxrank = max_rank


def _set_rank_levels(ability, levels: list[int], diff: SpellDiff) -> None:
    # An old document without levels (before the migration) gets them silently.
    if ability.rank_levels and ability.rank_levels != levels:
        diff.lines.append(f"Rank levels: {_level_list(ability.rank_levels)} ⇒ {_level_list(levels)}")
    ability.rank_levels = levels


def _level_list(levels: list[int]) -> str:
    return "/".join(map(str, levels))


def _stat_lines(stats_owner: BaseModel, stats: dict) -> list[str]:
    """Sets the new stats. Only lines, never a validation: nothing hand-made depends on them."""
    lines = []
    for name, value in stats.items():
        before = getattr(stats_owner, name)
        if before != value:
            lines.append(f"{name}: {_format(before)} ⇒ {_format(value)}")
            setattr(stats_owner, name, value)
    return lines


def _pet_lines(champion: NewChampion, raw: RawChampion) -> list[str]:
    """Sets the new pet records; lines only for records the champion had before (a newly named pet gives none)."""
    before, champion.pet_records = champion.pet_records, pet_records(raw)
    return [f"{name} {line}" for name, record in champion.pet_records.items() if name in before
            for line in _stat_lines(before[name].copy(), record.dict())]


def _missile_lines(champion: NewChampion, raw: RawChampion) -> list[str]:
    """Sets the new missiles. A new speed reaches the rules by itself, so it's only a line, never a validation."""
    before, champion.missiles = champion.missiles, missiles(raw.cdragon)
    return [f"{name} {line}" for name, missile in champion.missiles.items() if name in before
            for line in _stat_lines(before[name].copy(), missile.dict())]


def _format(value) -> str:
    return f"{value:g}" if isinstance(value, float) else str(getattr(value, "value", value))


def data_changes(lines: list[str]) -> list[Change]:
    return [Change(source=ChangeSource.DATA, text=line) for line in lines]
