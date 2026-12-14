"""Loads new patches and hotfixes. Champions come from CommunityDragon, Data Dragon and the wiki API, on the first
load, when patching forward and in a hotfix; summoner spells, items and runes the same way from CommunityDragon's
shared spells, items and perks."""
import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Awaitable, Callable

import aiohttp

import src.server.database as db
from src.server.loader.champion_builder import (SLOTS, LoadedSpell, build_champion, loaded_spells, missing_cooldowns,
                                                pet_characters, wiki_mismatches)
from src.server.loader.champion_patcher import (keep_earlier_changes, patch_champion, recorded_changes,
                                                spells_from_document)
from src.server.loader.champion_source import (CDRAGON, PBE, cdragon_folder, cdragon_version, fetch_build,
                                               fetch_champion_data, fetch_strings, load_raw_champion)
from src.server.loader.helper import SafeSession, info_loader, riot_to_wiki_patch
from src.server.loader.images import (CLIENT_DATA, load_champion_images, load_item_image, load_masterwork_border, load_rune_image,
                                     load_rune_tree_icons, load_summonerspell_image)
from src.server.loader.item_builder import (ROLE_QUEST_REWARDS, build_item, item_from_document, loaded_item,
                                            missing_role_quest_rewards, patch_item, rift_items, unknown_stat_fields)
from src.server.loader.item_builder import wiki_mismatches as item_wiki_mismatches
from src.server.loader.item_source import fetch_item_data, fetch_item_list, fetch_items_bin, load_raw_item
from src.server.loader.names import DDragonName, NameDictionary, ddragon_notes, load_name_dictionaries
from src.server.loader.patch_notes import fetch_patch_page, hotfix_dates, hotfix_notes, notes_with_hotfixes
from src.server.loader.patch_source import (fetch_patch_list, is_complete, is_newer, new_on_pbe, patches_to_load,
                                            preview_is_current, preview_name)
from src.server.loader.patchexceptions import LoadError, PatcherError, ScrapeError
from src.server.loader.rune_builder import (SHARD_TREE_ID, RuneEntry, build_rune, loaded_rune, patch_rune,
                                            rune_from_document, shard_entries, tree_entries, unknown_shard)
from src.server.loader.rune_builder import wiki_mismatches as rune_wiki_mismatches
from src.server.loader.rune_source import (fetch_perks_bin, fetch_rune_trees, fetch_rune_wiki_pages, load_raw_rune,
                                           perk_records, tree_icons)
from src.server.loader.summonerspell_builder import (SMITE_UPGRADES, build_summonerspell, patch_summonerspell,
                                                     rift_spells, spell_from_document, summoner_spell)
from src.server.loader.summonerspell_builder import wiki_mismatches as spell_wiki_mismatches
from src.server.loader.summonerspell_source import (fetch_shared_bin, fetch_spell_data, fetch_summonerspell_list,
                                                    load_raw_summonerspell)
from src.server.models.change import Change, unrecorded, with_hotfix_lines
from src.server.models.champion import Champion, NewChampion, RawChampion, WikiTemplate
from src.server.models.item import Item, NewItem, RawItem
from src.server.models.json_validation import ChampionJson, ChampionsJson, ItemJson, SummonerspellJson
from src.server.models.patch import NewPatch, Patch
from src.server.models.rune import NewRune, RawRune, Rune
from src.server.models.summonerspell import NewSummonerspell, RawSummonerspell, Summonerspell
from src.server.utils.logger import clear_load_log


patch_logger = logging.getLogger("liandrys.patch")
load_logger = logging.getLogger("liandrys.load")

DDRAGON = "https://ddragon.leagueoflegends.com/cdn/"
PBE_CHAMPIONS = f"{CDRAGON}{PBE}/{CLIENT_DATA}v1/champion-summary.json"
CHAMPION_CONCURRENCY = 5  # the wiki API answers too many parallel requests with 429
ITEM_CONCURRENCY = 10
TIMEOUT = aiohttp.ClientTimeout(total=600)

patch_load_lock = asyncio.Lock()
TYPES = ("champion", "item", "rune", "summonerspell")


@dataclass
class Progress:
    patch: NewPatch
    kind: str  # "load", "patch", "preview" or "hotfix"


progress: Progress | None = None


@dataclass
class SpellSources:
    """What every summoner spell of a load reads, downloaded once."""
    build: str
    shared: dict
    strings: dict[str, str]
    spell_data: dict[str, dict]
    items: dict  # items.cdtb.bin.json for Primal Smite's pets; empty without Smite's upgrades


@dataclass
class ItemSources:
    """What every item of a load reads, downloaded once."""
    build: str
    items: dict  # items.cdtb.bin.json
    shared: dict  # shared.cdtb.bin.json, for actives whose spell lives there (HextechGunbladeSpell)
    strings: dict[str, str]
    item_data: dict[str, dict]  # Module:ItemData by Data Dragon's id


ItemEntry = tuple[str, ItemJson]  # Data Dragon's id and list entry


@dataclass
class RuneSources:
    """What every rune of a load reads, downloaded once, and every rune with its place (trees and shard rows)."""
    build: str
    records: dict[int, dict]  # perks.cdtb.bin.json's perks by id
    strings: dict[str, str]
    wiki_pages: dict[str, WikiTemplate] | None  # data templates and articles by title; None: the wiki was down
    wiki_names: dict[int, str]  # the wiki page of each tree rune
    entries: list[RuneEntry]
    trees: dict[int, tuple[str, str]] = field(default_factory=dict)  # tree id -> name, icon asset


@dataclass
class Hotfix:
    build: str
    build_changed: bool
    wiki_dates: list[datetime] = field(default_factory=list)
    wiki_read: bool = True  # False: the wiki was down, so its hotfixes wait for a run that reads them


PatchKeys = dict[str, list]  # per type, the keys of the objects the patch's lists hold (db.count_patch_documents)


async def load_data() -> None:
    """Entry point: the live patches first, then the PBE preview built on the latest of them."""
    if patch_load_lock.locked():
        load_logger.info("[LOAD] Patch data is already loading — skipping this call.")
        return
    async with patch_load_lock:
        clear_load_log()
        try:
            await _load_all()
        finally:
            _set_progress(None)


async def _load_all() -> None:
    if outdated := {kind: count for kind, count in (await db.count_outdated_documents()).items() if count}:
        # It would copy the old documents forward stamped as up to date, so the migration would skip them.
        load_logger.error(f"[LOAD] Documents need the migration first: {outdated}")
        return
    try:
        latest = await load_live()
    except Exception as e:
        patch_logger.exception(f"[PATCH] [UNEXPECTED] ❌ {type(e).__name__}: {e}")
        load_logger.error("[LOAD] Patch load failed!")
        return
    if latest is None:
        return
    try:
        await update_preview(latest)
    except Exception as e:
        patch_logger.exception(f"[PATCH] [PREVIEW] ❌ {type(e).__name__}: {e}")
        load_logger.error("[LOAD] PBE preview load failed!")


def _set_progress(value: Progress | None) -> None:
    global progress
    progress = value


async def load_progress() -> dict | None:
    """What the running load is at, counted from the stored documents like the patch's own counters. A hotfix
    overwrites documents in place, so it has nothing to count."""
    if progress is None:
        return None
    current = {"patch": progress.patch.patch, "kind": progress.kind, "counts": None}
    if progress.kind != "hotfix":
        loaded = await db.count_patch_documents(progress.patch.patch)
        current["counts"] = {type_: {"loaded": loaded[f"loaded_{type_}_count"],
                                     "total": getattr(progress.patch, f"{type_}_count")} for type_ in TYPES}
    return current


async def load_live() -> NewPatch | None:
    """A first load (then None), or: finishes an unfinished patch, hotfixes the latest patch and loads every newer one."""
    patches, hotfix = await check_updates()
    latest = await db.fetch_patch_latest()
    if latest is None:
        await load_fresh_database(patches[-1])
        return None
    if not is_complete(latest):
        # Newer patches build on this one, so they wait until it is complete.
        latest = await resume(latest)
        if not is_complete(latest):
            load_logger.error(f"[LOAD] Patch {latest.patch} is still incomplete, newer patches wait until it is.")
            return None
        patches = [patch for patch in patches if patch != latest.patch]
        # The resumed patch kept the build of its first run, so a hotfix since then shows now.
        hotfix = await check_hotfix(latest)
    if not patches and not hotfix:
        load_logger.info("[LOAD] Patch is up to date, no new data to load.")
    # The hotfix comes first, so the next patch starts from the corrected data.
    if hotfix and not await load_hotfix(latest, hotfix):
        if patches:
            load_logger.error(f"[LOAD] Newer patches wait until the hotfix of {latest.patch} is complete.")
        return None
    if patches:
        latest = await load_patches(patches, latest)
    return latest


async def check_updates() -> tuple[list[str], Hotfix | None]:
    latest = await db.fetch_patch_latest()
    async with aiohttp.ClientSession(timeout=TIMEOUT) as aio_session:
        session = SafeSession(aio_session)
        patches = patches_to_load(latest, await fetch_patch_list(session))
        return patches, await pending_hotfix(session, latest) if is_complete(latest) else None


async def check_preview() -> str | None:
    """The PBE preview the next load would (re)build, decided like `update_preview`. Ask it only when no live patch
    waits: the load builds the preview on top of that new patch, so the stored one would give the wrong answer."""
    latest = await db.fetch_patch_latest()
    if latest is None or not is_complete(latest):
        return None
    async with aiohttp.ClientSession(timeout=TIMEOUT) as aio_session:
        build = await fetch_build(SafeSession(aio_session), PBE)
    name = preview_name(build)
    if not is_newer(name, latest.patch):
        return None
    previews = await db.fetch_previews()
    return None if any(preview_is_current(preview, name, build, latest) for preview in previews) else name


async def check_hotfix(patch: NewPatch) -> Hotfix | None:
    async with aiohttp.ClientSession(timeout=TIMEOUT) as aio_session:
        return await pending_hotfix(SafeSession(aio_session), patch)


async def pending_hotfix(session: SafeSession, patch: NewPatch) -> Hotfix | None:
    """A new CommunityDragon build, or a wiki hotfix from a later day than the last load or hotfix run. The wiki is
    only the second net: while it is down, a new build still counts."""
    build = await fetch_build(session, cdragon_folder(patch))
    # Wiki hotfixes only carry a day; one added later on the day of a run is missed (CDragon's build still catches it).
    last_run = (patch.updated_at or patch.timestamp).date()
    dates = await _wiki_hotfix_dates(session, patch.patch)
    new_dates = [date for date in dates or [] if date.date() > last_run]
    if build == patch.build and not new_dates:
        return None
    return Hotfix(build, build != patch.build, new_dates, wiki_read=dates is not None)


async def _wiki_hotfix_dates(session: SafeSession, patch_name: str) -> list[datetime] | None:
    if (page := await _patch_page_or_nothing(session, patch_name)) is None:
        return None
    try:
        return hotfix_dates(page)
    except ScrapeError as e:
        patch_logger.warning(f"[PATCH] [WIKI] Hotfixes of {patch_name} not readable: {e}")
        return None


async def _patch_page_or_nothing(session: SafeSession, patch_name: str) -> str | None:
    try:
        return await fetch_patch_page(session, riot_to_wiki_patch(patch_name))
    except (LoadError, RuntimeError) as e:
        patch_logger.warning(f"[PATCH] [WIKI] Patch page of {patch_name} not loaded, no wiki hotfixes: {e}")
        return None


async def resume(patch: Patch) -> NewPatch:
    """An unfinished patch is finished the way it started: patched forward from the live patch before it, so the
    missing objects get their hand-made part, or loaded fresh if it is the first. Stored objects are skipped, and the
    patch keeps the timestamp and build of its first run: those objects came from that build."""
    previous = await db.fetch_patch_before(patch.patch)
    if previous is None:
        return await load_fresh_database(patch.patch)
    return await load_patches([patch.patch], previous)


async def load_fresh_database(patch_name: str) -> NewPatch:
    _log_section(f"Loading fresh database for patch {patch_name}")
    start = time.monotonic()

    async with aiohttp.ClientSession(timeout=TIMEOUT) as aio_session:
        session = SafeSession(aio_session)
        champions = await fetch_champion_list(session, patch_name)
        items = await fetch_item_list(session, patch_name)
        summonerspells = await fetch_summonerspell_list(session, patch_name)
        runes = await fetch_rune_entries(session, patch_name)
        names = await name_dictionaries(session, champions, items, runes, summonerspells)
        summonerspells = rift_spells(summonerspells)
        sources = await item_sources(session, cdragon_version(patch_name))
        items = rift_items(items, sources.item_data)
        rune_data = await rune_sources(session, cdragon_version(patch_name), runes, names["runes"])
        keys = _patch_keys(champions, items, rune_data.entries, summonerspells)
        patch = await _resumed_or_new_patch(patch_name, NewPatch(patch=patch_name))
        _set_totals(patch, keys)
        _set_progress(Progress(patch, "load"))

        results = await asyncio.gather(
            load_all_champions(champions, session, patch, names["champions"]),
            load_all_items(items, session, patch, sources),
            load_all_runes(session, patch, rune_data),
            load_all_summonerspells(summonerspells, session, patch, names["summonerspells"]),
            return_exceptions=True,
        )

    for result in results:
        if isinstance(result, Exception):
            _log_error("PATCH", patch_name, result)
    await _store_patch(patch, keys)
    load_logger.info(f"[LOAD] Loaded {patch.loaded_total_count} / {patch.total_count} objects "
                     f"in {time.monotonic() - start:.2f} seconds")
    return patch


async def _resumed_or_new_patch(patch_name: str, new_patch: NewPatch) -> NewPatch:
    # An unfinished load of the same patch keeps its timestamp and build; existing objects are skipped.
    latest = await db.fetch_patch_latest()
    if latest and latest.patch == patch_name:
        return latest
    return new_patch


def _patch_keys(champions: list[ChampionJson], items: list[ItemEntry], runes: list[RuneEntry],
                summonerspells: list[SummonerspellJson]) -> PatchKeys:
    return {"champion": [entry.id_ for entry in champions], "item": [item_id for item_id, _ in items],
            "rune": [entry.key for entry in runes], "summonerspell": [entry.id_ for entry in summonerspells]}


def _set_totals(patch: NewPatch, keys: PatchKeys) -> None:
    for type_, type_keys in keys.items():
        setattr(patch, f"{type_}_count", len(type_keys))


async def _store_patch(patch: NewPatch, keys: PatchKeys) -> None:
    # Counted from the documents, not per stored object: objects of a killed run count too. Only the objects of this
    # run's lists count, against totals from the same lists, so leftovers of a run with other lists can't block it.
    _set_totals(patch, keys)
    for counter, count in (await db.count_patch_documents(patch.patch, keys)).items():
        setattr(patch, counter, count)
    patch.update_totals()
    await db.upsert_patch(patch)


async def _store_hotfixed_patch(patch: NewPatch) -> None:
    # A hotfix adds no objects: only the changed counters move, the loaded ones stay as its load counted them.
    for counter, count in (await db.count_patch_documents(patch.patch)).items():
        if counter.startswith("changed_"):
            setattr(patch, counter, count)
    patch.update_totals()
    await db.upsert_patch(patch)


async def fetch_champion_list(session: SafeSession, patch: str) -> list[ChampionJson]:
    """Data Dragon's list: key, max ranks, resource type and images, which CommunityDragon's champion file lacks."""
    data = await session.get_json(f"{DDRAGON}{patch}/data/en_GB/championFull.json")
    if not data:
        raise PatcherError(f"No champion list for patch {patch}", "Data Dragon's championFull.json is missing")
    return [ChampionJson(**champion) for champion in ChampionsJson(**data).data.values()]


async def name_dictionaries(session: SafeSession, champions: list[ChampionJson], items: list[tuple[str, ItemJson]],
                            runes: list[RuneEntry], summonerspells: list[SummonerspellJson]) -> dict[str, NameDictionary]:
    """Only Summoner's Rift: other modes' objects (Arena vouchers, Poro Toss, ...) keep Data Dragon's name."""
    entries = {
        "champions": [DDragonName(champion.id_, champion.name) for champion in champions],
        "items": [DDragonName(item_id, item.name) for item_id, item in items if item.maps.get("11")],
        "runes": [DDragonName(str(rune.rune_id), rune.name) for rune in runes if not rune.is_shard],
        "summonerspells": [DDragonName(spell.id_, spell.name) for spell in summonerspells if "CLASSIC" in spell.modes],
    }
    try:
        names = await load_name_dictionaries(session, entries, info_loader().wikiNames)
    except (LoadError, RuntimeError) as e:
        # Without the wiki the old behavior stays: Data Dragon's names.
        patch_logger.warning(f"[PATCH] [NAMES] Wiki names not loaded, Data Dragon's names are used: {e}")
        names = {type_: NameDictionary() for type_ in entries}
    return names


async def load_all_champions(champions: list[ChampionJson], session: SafeSession, patch: NewPatch,
                             names: NameDictionary = NameDictionary()) -> None:
    version = cdragon_folder(patch)
    build = await fetch_build(session, version)
    _keep_first_build(patch, build)
    strings = await fetch_strings(session, version)
    champion_data = await _champion_data_or_nothing(session)

    async def load(entry: ChampionJson) -> None:
        await load_champion(entry, session, patch, build, strings, champion_data.get(entry.id_, {}),
                            names.wiki_name(entry.id_, entry.name))

    await _each_champion(champions, load, "load")


def _keep_first_build(patch: NewPatch, build: str) -> None:
    # A resumed patch keeps the build its first run loaded: a hotfix since then must still show (pending_hotfix).
    patch.build = patch.build or build


async def _each_champion(champions: list[ChampionJson], load: Callable[[ChampionJson], Awaitable[None]],
                         action: str) -> int:
    """Loads them all, logs each failure and returns how many failed."""
    semaphore = asyncio.Semaphore(CHAMPION_CONCURRENCY)

    async def limited(entry: ChampionJson) -> None:
        async with semaphore:
            await load(entry)

    results = await asyncio.gather(*(limited(entry) for entry in champions), return_exceptions=True)
    for entry, result in zip(champions, results):
        if isinstance(result, Exception):
            _log_error("CHAMPION", entry.name, result)
            load_logger.error(f"[CHAMPION] {entry.name} ❌ Failed to {action}")
    return sum(isinstance(result, Exception) for result in results)


async def _champion_data_or_nothing(session: SafeSession) -> dict[str, dict]:
    # Only a cross-check and the last change; champions load without it.
    try:
        return await fetch_champion_data(session)
    except (LoadError, RuntimeError, ValueError, KeyError) as e:
        patch_logger.warning(f"[CHAMPION] [WIKI] Module:ChampionData not loaded, no cross-check: {e}")
        return {}


async def load_champion(entry: ChampionJson, session: SafeSession, patch: NewPatch, build: str,
                        strings: dict[str, str], champion_data: dict | None = None, wiki_name: str | None = None) -> None:
    if await db.exists_champion_by_name(entry.name, patch.patch):
        return
    raw = await _stored_raw_champion(entry, session, patch, build, strings, champion_data, wiki_name)
    await _store_champion(build_champion(raw, entry), raw, session, patch)
    load_logger.info(f"[CHAMPION] {entry.name} ✔ Loaded successfully")


async def _stored_raw_champion(entry: ChampionJson, session: SafeSession, patch: NewPatch, build: str,
                               strings: dict[str, str], champion_data: dict | None, wiki_name: str | None,
                               pet_characters: frozenset[str] = frozenset()) -> RawChampion:
    raw = await _downloaded_raw_champion(entry, session, patch, build, strings, champion_data, wiki_name,
                                         pet_characters)
    # Stored before building, so a champion the builder can't handle still has its raw data to look at.
    await db.upsert_raw_champion(raw)
    return raw


async def _downloaded_raw_champion(entry: ChampionJson, session: SafeSession, patch: NewPatch, build: str,
                                   strings: dict[str, str], champion_data: dict | None,
                                   wiki_name: str | None, pet_characters: frozenset[str] = frozenset()) -> RawChampion:
    raw = await load_raw_champion(session, patch.patch, cdragon_folder(patch), entry.id_, wiki_name or entry.name,
                                  build, strings, champion_data, pet_characters)
    for character in sorted(pet_characters - raw.pets.keys()):
        patch_logger.warning(f"[CHAMPION] [PET] [{entry.name}] No CommunityDragon character '{character}', its pet "
                             f"keeps no record")
    if not raw.wiki:
        patch_logger.warning(f"[CHAMPION] [WIKI] [{entry.name}] No wiki data templates found")
    if not raw.champion_data:
        patch_logger.warning(f"[CHAMPION] [WIKI] [{entry.name}] Not in Module:ChampionData")
    return raw


async def _store_champion(champion: NewChampion, raw: RawChampion, session: SafeSession, patch: NewPatch) -> None:
    await _check_champion(champion, raw, session, patch)
    await db.add_champion(champion)


async def _check_champion(champion: NewChampion, raw: RawChampion, session: SafeSession, patch: NewPatch) -> None:
    """Missing cooldowns, the wiki cross-check and the images, on a first load, a patch and a hotfix."""
    _warn_missing_cooldowns(champion)
    for mismatch in wiki_mismatches(champion, raw.champion_data):
        patch_logger.warning(f"[CHAMPION] [WIKI] [{champion.name}] {mismatch}")
    for failure in await load_champion_images(session, champion, raw, cdragon_folder(patch)):
        patch_logger.warning(f"[CHAMPION] [IMAGE] [{champion.name}] {failure}")


def _warn_missing_cooldowns(champion: NewChampion) -> None:
    for slot in missing_cooldowns(champion):
        patch_logger.warning(f"[CHAMPION] [COOLDOWN] [{champion.name}] {slot.upper()} {getattr(champion, slot).name}: "
                             f"CDragon has no cooldown, enter it by hand (\"0\" if it has none)")


async def load_patches(patches: list[str], latest: NewPatch) -> NewPatch:
    """Patches forward one patch at a time, each from the one before."""
    for patch_name in patches:
        await _drop_previews(up_to=patch_name)
        try:
            latest = await load_patch(patch_name, latest)
        except Exception as e:
            patch_logger.exception(f"[PATCH] [PATCH] [{patch_name}] ❌ Failed to load patch: {e}")
            await _clean_up(patch_name)
            raise
    return latest


async def _drop_previews(up_to: str) -> None:
    # The released patch replaces its preview, which may carry the same name and would otherwise count as loaded.
    for preview in await db.fetch_previews():
        if not is_newer(preview.patch, up_to):
            await _clean_up(preview.patch)


async def _clean_up(patch_name: str) -> None:
    """Removes a failed patch's documents, so the next run starts it over."""
    result = await db.clear_patch(patch_name)
    if not result["cleanup_successful"]:
        patch_logger.error(f"[PATCH] [CLEANUP] [{patch_name}] ❌ Cleanup failed!")
        return
    patch_logger.warning(f"[PATCH] [CLEANUP] [{patch_name}] Cleaned up.")
    for key, count in result.items():
        if key != "cleanup_successful":
            patch_logger.info(f"[PATCH] [CLEANUP] [{patch_name}] - {key}: {count} document(s) removed")


async def load_patch(patch_name: str, old_patch: NewPatch) -> NewPatch:
    _log_section(f"Loading patch {patch_name}")
    async with aiohttp.ClientSession(timeout=TIMEOUT) as aio_session:
        session = SafeSession(aio_session)
        notes = notes_with_hotfixes(await fetch_patch_page(session, riot_to_wiki_patch(patch_name)))
        patch = await _resumed_or_new_patch(patch_name, _next_patch(patch_name, old_patch))
        return await _patch_forward(session, patch, old_patch, notes)


def _next_patch(patch_name: str, old_patch: NewPatch, preview: bool = False) -> NewPatch:
    return NewPatch(patch=patch_name, preview=preview, champion_count=old_patch.champion_count,
                    item_count=old_patch.item_count, rune_count=old_patch.rune_count,
                    summonerspell_count=old_patch.summonerspell_count)


async def _patch_forward(session: SafeSession, patch: NewPatch, old_patch: NewPatch, notes: dict) -> NewPatch:
    """Every type patched forward from the old patch. Data Dragon has no PBE, so a preview takes the old patch's lists."""
    start = time.monotonic()
    _set_progress(Progress(patch, "preview" if patch.preview else "patch"))
    lists, folder = (old_patch.patch if patch.preview else patch.patch), cdragon_folder(patch)
    champions = await fetch_champion_list(session, lists)
    items = await fetch_item_list(session, lists)
    summonerspells = await fetch_summonerspell_list(session, lists)
    runes = await fetch_rune_entries(session, lists)
    names = await name_dictionaries(session, champions, items, runes, summonerspells)
    notes = ddragon_notes(notes, names)
    if patch.preview:
        await _log_new_on_pbe(session, champions)
    await patch_all_champions(champions, notes.get("champions", {}), session, patch, old_patch, names["champions"])
    sources = await item_sources(session, folder)
    items = rift_items(items, sources.item_data)
    await patch_all_items(items, notes.get("items", {}), session, patch, old_patch, sources)
    rune_data = await rune_sources(session, folder, runes, names["runes"])
    await patch_all_runes(notes.get("runes", {}), session, patch, old_patch, rune_data)
    summonerspells = rift_spells(summonerspells)
    await patch_all_summonerspells(summonerspells, notes.get("summonerspells", {}), session, patch, old_patch,
                                   names["summonerspells"])
    await _store_patch(patch, _patch_keys(champions, items, rune_data.entries, summonerspells))
    load_logger.info(f"[LOAD] Patched {patch.loaded_total_count} / {patch.total_count} objects "
                     f"in {time.monotonic() - start:.2f} seconds")
    return patch


async def update_preview(live: NewPatch) -> None:
    """Reloads the PBE preview when the PBE has a new build or the live patch got a hotfix since. Once the PBE shows the
    live patch (release day, before it moves on), there is no preview."""
    async with aiohttp.ClientSession(timeout=TIMEOUT) as aio_session:
        session = SafeSession(aio_session)
        build = await fetch_build(session, PBE)
        name = preview_name(build)
        previews = await db.fetch_previews()
        ahead = is_newer(name, live.patch)
        if ahead and any(preview_is_current(preview, name, build, live) for preview in previews):
            load_logger.info(f"[LOAD] PBE preview {name} is up to date.")
            return
        for preview in previews:
            await _clean_up(preview.patch)
        if not ahead:
            load_logger.info(f"[LOAD] The PBE shows patch {name}, no preview until it moves on.")
            return
        await load_preview(session, name, live)


async def load_preview(session: SafeSession, patch_name: str, live: NewPatch) -> NewPatch:
    """The PBE patched forward from the live patch, without patch notes (the wiki page is a stub until release)."""
    _log_section(f"Loading PBE preview of patch {patch_name}")
    patch = _next_patch(patch_name, live, preview=True)
    # Stored first, so an interrupted load leaves no documents that look live; its build follows at the end.
    await db.upsert_patch(patch)
    return await _patch_forward(session, patch, live, {})


async def _log_new_on_pbe(session: SafeSession, champions: list[ChampionJson]) -> None:
    try:
        summary = await session.get_json(PBE_CHAMPIONS)
    except (LoadError, RuntimeError):
        summary = None
    if not isinstance(summary, list):
        patch_logger.warning("[CHAMPION] [PREVIEW] The PBE's champion list didn't load, new champions stay unseen")
        return
    for alias in new_on_pbe(summary, champions):
        patch_logger.warning(f"[CHAMPION] [PREVIEW] [{alias}] Only on the PBE, left out of the preview "
                             f"(it needs Data Dragon's list entry)")


async def patch_all_champions(champions: list[ChampionJson], notes: dict, session: SafeSession, patch: NewPatch,
                              old_patch: NewPatch, names: NameDictionary = NameDictionary()) -> None:
    """Champions of the old patch are patched forward, new ones get a first load.
    `notes` are the patch notes' {"changed": {champion: {ability: [lines]}}}, with Data Dragon's names."""
    version = cdragon_folder(patch)
    build = await fetch_build(session, version)
    _keep_first_build(patch, build)
    strings = await fetch_strings(session, version)
    champion_data = await _champion_data_or_nothing(session)
    previous = {champion.champion_id: champion
                for champion in await db.fetch_champions_by_patch(old_patch.patch)}
    patch.champion_count = len(champions)

    async def load(entry: ChampionJson) -> None:
        data = champion_data.get(entry.id_, {})
        wiki_name = names.wiki_name(entry.id_, entry.name)
        if entry.id_ not in previous:
            await load_champion(entry, session, patch, build, strings, data, wiki_name)
            return
        champion_notes = notes.get("changed", {}).get(entry.name, {})
        await patch_one_champion(entry, previous[entry.id_], champion_notes, session, patch, old_patch, build,
                                 strings, data, wiki_name)

    await _each_champion(champions, load, "patch")


async def patch_one_champion(entry: ChampionJson, old_champion: Champion, notes: dict[str, list[Change]],
                             session: SafeSession, patch: NewPatch, old_patch: NewPatch, build: str,
                             strings: dict[str, str], champion_data: dict, wiki_name: str | None = None) -> None:
    if await db.exists_champion_by_name(entry.name, patch.patch):
        return
    raw = await _stored_raw_champion(entry, session, patch, build, strings, champion_data, wiki_name,
                                     pet_characters(old_champion))
    result = patch_champion(old_champion, await _old_spells(old_champion, old_patch), raw, entry, notes)
    for name, reasons in result.unvalidated.items():
        patch_logger.info(f"[CHAMPION] [PATCH] [{entry.name}] {name} unvalidated: {'; '.join(reasons)}")
    await _store_champion(result.champion, raw, session, patch)
    load_logger.info(f"[CHAMPION] {entry.name} ✔ Patched successfully")


async def load_hotfix(patch: Patch, hotfix: Hotfix) -> bool:
    """Overwrites the patch: champions are compared with their own raw data, the other types get the wiki's lines.
    Returns whether every object took it."""
    _log_section(f"Hotfix for patch {patch.patch}: build {hotfix.build}, wiki hotfixes {hotfix.wiki_dates}")
    start, hotfixed_at = time.monotonic(), datetime.now()
    _set_progress(Progress(patch, "hotfix"))
    async with aiohttp.ClientSession(timeout=TIMEOUT) as aio_session:
        session = SafeSession(aio_session)
        wikitext = await _patch_page_or_nothing(session, patch.patch)
        if wikitext is None:
            hotfix.wiki_read, hotfix.wiki_dates, wikitext = False, [], ""
        champions = await fetch_champion_list(session, patch.patch)
        items = await fetch_item_list(session, patch.patch)
        summonerspells = await fetch_summonerspell_list(session, patch.patch)
        runes = await fetch_rune_entries(session, patch.patch)
        names = await name_dictionaries(session, champions, items, runes, summonerspells)
        notes = ddragon_notes(hotfix_notes(wikitext, hotfix.wiki_dates), names)
        champion_notes = notes["champions"]["changed"]
        spell_notes = notes.get("summonerspells", {}).get("changed", {})
        item_notes = notes.get("items", {}).get("changed", {})
        summonerspells = rift_spells(summonerspells)
        sources = await item_sources(session, cdragon_folder(patch))
        items = rift_items(items, sources.item_data)
        if not hotfix.build_changed:
            champions = [entry for entry in champions if entry.name in champion_notes]
            summonerspells = [entry for entry in summonerspells if entry.name in spell_notes]
            items = [entry for entry in items if entry[1].name in item_notes]
        failed = await hotfix_all_champions(champions, champion_notes, session, patch, hotfixed_at, names["champions"])
        failed += await hotfix_all_summonerspells(summonerspells, spell_notes, session, patch, hotfixed_at,
                                                  names["summonerspells"])
        failed += await hotfix_all_items(items, item_notes, session, patch, hotfixed_at, sources)
        rune_count, failed_runes = await hotfix_runes(runes, notes.get("runes", {}).get("changed", {}), session, patch,
                                                      hotfix, hotfixed_at, names["runes"])
    complete = not failed + failed_runes
    if not complete:
        # Without the new build and run date the next run repeats the hotfix; what worked now gives no new lines then.
        load_logger.error(f"[LOAD] Hotfix incomplete: {failed + failed_runes} object(s) failed, the next run repeats it.")
    else:
        patch.build = hotfix.build
        if hotfix.wiki_read:  # the run date hides the wiki's hotfixes up to today from the next check
            patch.updated_at = hotfixed_at
    await _store_hotfixed_patch(patch)
    load_logger.info(f"[LOAD] Hotfixed {len(champions)} champions, {len(summonerspells)} summoner spells, "
                     f"{len(items)} items and {rune_count} runes in {time.monotonic() - start:.2f} seconds")
    return complete


async def hotfix_all_champions(champions: list[ChampionJson], notes: dict, session: SafeSession, patch: Patch,
                               hotfixed_at: datetime, names: NameDictionary = NameDictionary()) -> int:
    """`notes` are the hotfixes' {champion: {ability: [lines]}}, with Data Dragon's names."""
    version = cdragon_folder(patch)
    build = await fetch_build(session, version)
    strings = await fetch_strings(session, version)
    champion_data = await _champion_data_or_nothing(session)
    current = {champion.champion_id: champion for champion in await db.fetch_champions_by_patch(patch.patch)}

    async def load(entry: ChampionJson) -> None:
        if entry.id_ not in current:
            patch_logger.warning(f"[CHAMPION] [HOTFIX] [{entry.name}] Not in patch {patch.patch}, skipped")
            return
        await hotfix_one_champion(entry, current[entry.id_], notes.get(entry.name, {}), session, patch, hotfixed_at,
                                  build, strings, champion_data.get(entry.id_, {}),
                                  names.wiki_name(entry.id_, entry.name))

    return await _each_champion(champions, load, "hotfix")


async def hotfix_one_champion(entry: ChampionJson, current: Champion, notes: dict[str, list[Change]],
                              session: SafeSession, patch: Patch, hotfixed_at: datetime, build: str,
                              strings: dict[str, str], champion_data: dict, wiki_name: str | None = None) -> None:
    old_spells = await _old_spells(current, patch)
    raw = await _downloaded_raw_champion(entry, session, patch, build, strings, champion_data, wiki_name,
                                         pet_characters(current))
    result = patch_champion(current, old_spells, raw, entry, _unrecorded_notes(notes, recorded_changes(current)))
    for name, reasons in result.unvalidated.items():
        patch_logger.info(f"[CHAMPION] [HOTFIX] [{entry.name}] {name} unvalidated: {'; '.join(reasons)}")
    keep_earlier_changes(result.champion, current, hotfixed_at)
    await _check_champion(result.champion, raw, session, patch)
    await db.update_champion(Champion(id=current.id, **result.champion.dict()))
    # Stored last: if anything before fails, the old raw data stays and the retried hotfix still sees the diff.
    await db.upsert_raw_champion(raw)
    load_logger.info(f"[CHAMPION] {entry.name} ✔ Hotfixed")


def _unrecorded_notes(notes: dict[str, list[Change]], recorded: list[Change]) -> dict[str, list[Change]]:
    # A retried hotfix finds its lines again; they were judged in the earlier run ("patch notes only" would be wrong).
    lines = {name: unrecorded(changes, recorded) for name, changes in notes.items()}
    return {name: changes for name, changes in lines.items() if changes}


async def _old_spells(old_champion: Champion, old_patch: NewPatch) -> dict[str, LoadedSpell]:
    # Rebuilt from the old raw data with today's translator, so a translator change doesn't look like a patch change.
    old_raw = await db.fetch_raw_champion(old_champion.champion_id, old_patch.patch)
    if old_raw is None:
        patch_logger.warning(f"[CHAMPION] [PATCH] [{old_champion.name}] No raw data of the old patch, comparing with "
                             f"the stored values (structure changes stay unseen)")
        return spells_from_document(old_champion)
    return loaded_spells(old_raw, {slot: getattr(old_champion, slot).maxrank for slot in SLOTS},
                         old_champion.extra_abilities)


async def load_all_summonerspells(spells: list[SummonerspellJson], session: SafeSession, patch: NewPatch,
                                  names: NameDictionary = NameDictionary()) -> None:
    sources = await _spell_sources(session, patch, spells)
    await _each_summonerspell(spells, lambda entry: load_summonerspell(entry, session, patch, sources, names), "load")


async def _spell_sources(session: SafeSession, patch: NewPatch, spells: list[SummonerspellJson]) -> SpellSources:
    version = cdragon_folder(patch)
    upgrades = any(entry.id_ in SMITE_UPGRADES for entry in spells)
    return SpellSources(build=await fetch_build(session, version), shared=await fetch_shared_bin(session, version),
                        strings=await fetch_strings(session, version), spell_data=await _spell_data_or_nothing(session),
                        items=await fetch_items_bin(session, version) if upgrades else {})


async def _spell_data_or_nothing(session: SafeSession) -> dict[str, dict]:
    # Only a cross-check; summoner spells load without it.
    try:
        return await fetch_spell_data(session)
    except (LoadError, RuntimeError, ValueError, KeyError) as e:
        patch_logger.warning(f"[SUMMONERSPELL] [WIKI] Module:SpellData not loaded, no cross-check: {e}")
        return {}


async def _each_summonerspell(spells: list[SummonerspellJson], load: Callable[[SummonerspellJson], Awaitable[None]],
                              action: str) -> int:
    # Nine spells, one after the other: their wiki requests run next to the champions' and must not add to the 429s.
    failed = 0
    for entry in spells:
        try:
            await load(entry)
        except Exception as e:
            failed += 1
            _log_error("SUMMONERSPELL", entry.name, e)
            load_logger.error(f"[SUMMONERSPELL] {entry.name} ❌ Failed to {action}")
    return failed


async def load_summonerspell(entry: SummonerspellJson, session: SafeSession, patch: NewPatch, sources: SpellSources,
                             names: NameDictionary = NameDictionary()) -> None:
    if await db.exists_summonerspell_by_key(entry.id_, patch.patch):
        return
    raw = await _stored_raw_summonerspell(entry, session, patch, sources, names)
    await _store_summonerspell(build_summonerspell(raw, entry), raw, session, patch)
    load_logger.info(f"[SUMMONERSPELL] {entry.name} ✔ Loaded successfully")


async def _stored_raw_summonerspell(entry: SummonerspellJson, session: SafeSession, patch: NewPatch,
                                    sources: SpellSources, names: NameDictionary) -> RawSummonerspell:
    raw = await _downloaded_raw_summonerspell(entry, session, patch, sources, names)
    # Stored before building, so a spell the builder can't handle still has its raw data to look at.
    await db.upsert_raw_summonerspell(raw)
    return raw


async def _downloaded_raw_summonerspell(entry: SummonerspellJson, session: SafeSession, patch: NewPatch,
                                        sources: SpellSources, names: NameDictionary) -> RawSummonerspell:
    raw = await load_raw_summonerspell(session, entry.id_, names.wiki_name(entry.id_, entry.name), patch.patch,
                                       sources.build, sources.shared, sources.strings, sources.spell_data,
                                       sources.items)
    if not raw.wiki:
        patch_logger.warning(f"[SUMMONERSPELL] [WIKI] [{entry.name}] No wiki article found")
    if not raw.spell_data:
        patch_logger.warning(f"[SUMMONERSPELL] [WIKI] [{entry.name}] Not in Module:SpellData")
    return raw


async def _store_summonerspell(spell: NewSummonerspell, raw: RawSummonerspell, session: SafeSession,
                               patch: NewPatch) -> None:
    await _check_summonerspell(spell, raw, session, patch)
    await db.add_summonerspell(spell)


async def _check_summonerspell(spell: NewSummonerspell, raw: RawSummonerspell, session: SafeSession,
                               patch: NewPatch) -> None:
    """The wiki cross-check and the image, on a first load, a patch and a hotfix."""
    for mismatch in spell_wiki_mismatches(spell, raw.spell_data):
        patch_logger.warning(f"[SUMMONERSPELL] [WIKI] [{spell.name}] {mismatch}")
    for failure in await load_summonerspell_image(session, spell, raw, cdragon_folder(patch)):
        patch_logger.warning(f"[SUMMONERSPELL] [IMAGE] [{spell.name}] {failure}")


async def patch_all_summonerspells(spells: list[SummonerspellJson], notes: dict, session: SafeSession,
                                   patch: NewPatch, old_patch: NewPatch, names: NameDictionary = NameDictionary()) -> None:
    """Spells of the old patch are patched forward, new ones get a first load, missing ones are left behind.
    `notes` are the patch notes' {"changed": {spell: [lines]}, ...}, with Data Dragon's names."""
    sources = await _spell_sources(session, patch, spells)
    previous = {spell.key: spell for spell in await db.fetch_summonerspells_by_patch(old_patch.patch)}
    patch.summonerspell_count = len(spells)
    for key in previous.keys() - {entry.id_ for entry in spells}:
        load_logger.info(f"[SUMMONERSPELL] {previous[key].name} ✔ Not in patch {patch.patch} anymore, left behind")

    async def load(entry: SummonerspellJson) -> None:
        if entry.id_ not in previous:
            await load_summonerspell(entry, session, patch, sources, names)
            return
        spell_notes = notes.get("changed", {}).get(entry.name, [])
        await patch_one_summonerspell(entry, previous[entry.id_], spell_notes, session, patch, old_patch, sources, names)

    await _each_summonerspell(spells, load, "patch")


async def patch_one_summonerspell(entry: SummonerspellJson, old_spell: Summonerspell, notes: list[Change],
                                  session: SafeSession, patch: NewPatch, old_patch: NewPatch, sources: SpellSources,
                                  names: NameDictionary = NameDictionary()) -> None:
    if await db.exists_summonerspell_by_key(entry.id_, patch.patch):
        return
    raw = await _stored_raw_summonerspell(entry, session, patch, sources, names)
    result = patch_summonerspell(old_spell, await _old_summoner_spell(old_spell, old_patch), raw, entry, notes)
    if result.unvalidated:
        patch_logger.info(f"[SUMMONERSPELL] [PATCH] [{entry.name}] unvalidated: {'; '.join(result.unvalidated)}")
    await _store_summonerspell(result.summonerspell, raw, session, patch)
    load_logger.info(f"[SUMMONERSPELL] {entry.name} ✔ Patched successfully")


async def hotfix_all_summonerspells(spells: list[SummonerspellJson], notes: dict[str, list[Change]],
                                    session: SafeSession, patch: Patch, hotfixed_at: datetime,
                                    names: NameDictionary = NameDictionary()) -> int:
    """`notes` are the hotfixes' {spell: [lines]}, with Data Dragon's names."""
    if not spells:
        return 0
    sources = await _spell_sources(session, patch, spells)
    current = {spell.key: spell for spell in await db.fetch_summonerspells_by_patch(patch.patch)}

    async def load(entry: SummonerspellJson) -> None:
        if entry.id_ not in current:
            patch_logger.warning(f"[SUMMONERSPELL] [HOTFIX] [{entry.name}] Not in patch {patch.patch}, skipped")
            return
        await hotfix_one_summonerspell(entry, current[entry.id_], notes.get(entry.name, []), session, patch,
                                       hotfixed_at, sources, names)

    return await _each_summonerspell(spells, load, "hotfix")


async def hotfix_one_summonerspell(entry: SummonerspellJson, current: Summonerspell, notes: list[Change],
                                   session: SafeSession, patch: Patch, hotfixed_at: datetime, sources: SpellSources,
                                   names: NameDictionary = NameDictionary()) -> None:
    old_spell = await _old_summoner_spell(current, patch)
    raw = await _downloaded_raw_summonerspell(entry, session, patch, sources, names)
    result = patch_summonerspell(current, old_spell, raw, entry, unrecorded(notes, current.changes))
    if result.unvalidated:
        patch_logger.info(f"[SUMMONERSPELL] [HOTFIX] [{entry.name}] unvalidated: {'; '.join(result.unvalidated)}")
    spell = result.summonerspell
    spell.changes = with_hotfix_lines(current.changes, spell.changes, hotfixed_at)
    await _check_summonerspell(spell, raw, session, patch)
    await db.update_summonerspell(Summonerspell(id=current.id, **spell.dict()))
    await db.upsert_raw_summonerspell(raw)  # stored last, like a champion's
    load_logger.info(f"[SUMMONERSPELL] {entry.name} ✔ Hotfixed")


async def _old_summoner_spell(old_spell: NewSummonerspell, old_patch: NewPatch) -> LoadedSpell:
    # Rebuilt from the old raw data with today's translator, so a translator change doesn't look like a patch change.
    old_raw = await db.fetch_raw_summonerspell(old_spell.key, old_patch.patch)
    if old_raw is None:
        patch_logger.warning(f"[SUMMONERSPELL] [PATCH] [{old_spell.name}] No raw data of the old patch, comparing "
                             f"with the stored values (structure changes stay unseen)")
        return spell_from_document(old_spell)
    return summoner_spell(old_raw)


async def item_sources(session: SafeSession, version: str) -> ItemSources:
    return ItemSources(build=await fetch_build(session, version), items=await fetch_items_bin(session, version),
                       shared=await fetch_shared_bin(session, version), strings=await fetch_strings(session, version),
                       item_data=await _item_data_or_nothing(session))


async def _item_data_or_nothing(session: SafeSession) -> dict[str, dict]:
    # Items load without it, but get no class, effects or limitations, and the Rift filter falls back to Data Dragon.
    try:
        return await fetch_item_data(session)
    except (LoadError, RuntimeError, ValueError, KeyError) as e:
        patch_logger.warning(f"[ITEM] [WIKI] Module:ItemData not loaded, no classes, effects or cross-check: {e}")
        return {}


async def load_all_items(items: list[ItemEntry], session: SafeSession, patch: NewPatch, sources: ItemSources) -> None:
    _warn_missing_rewards(items)
    await _load_masterwork_border(session, patch, sources)
    await _each_item(items, lambda entry: load_item(entry, session, patch, sources), "load")


def _warn_missing_rewards(items: list[ItemEntry]) -> None:
    for item_id in missing_role_quest_rewards(items):
        patch_logger.warning(f"[ITEM] [ROLE QUEST] Reward {item_id} not in Data Dragon's list")


async def _load_masterwork_border(session: SafeSession, patch: NewPatch, sources: ItemSources) -> None:
    for failure in await load_masterwork_border(session, patch, sources.items, cdragon_folder(patch)):
        patch_logger.warning(f"[ITEM] [IMAGE] [Masterwork border] {failure}")


async def _each_item(items: list[ItemEntry], load: Callable[[ItemEntry], Awaitable[None]], action: str) -> int:
    # No wiki request per item, only its image, so more run in parallel than champions.
    semaphore = asyncio.Semaphore(ITEM_CONCURRENCY)

    async def limited(entry: ItemEntry) -> None:
        async with semaphore:
            await load(entry)

    results = await asyncio.gather(*(limited(entry) for entry in items), return_exceptions=True)
    for (_, entry), result in zip(items, results):
        if isinstance(result, Exception):
            _log_error("ITEM", entry.name, result)
            load_logger.error(f"[ITEM] {entry.name} ❌ Failed to {action}")
    return sum(isinstance(result, Exception) for result in results)


async def load_item(entry: ItemEntry, session: SafeSession, patch: NewPatch, sources: ItemSources) -> None:
    item_id, item_json = entry
    if await db.exists_item_by_item_id(item_id, patch.patch):
        return
    raw = await _stored_raw_item(item_id, item_json, patch, sources)
    await _store_item(build_item(raw, item_json), raw, session, patch)
    load_logger.info(f"[ITEM] {item_json.name} ✔ Loaded successfully")


async def _stored_raw_item(item_id: str, item_json: ItemJson, patch: NewPatch, sources: ItemSources) -> RawItem:
    raw = _downloaded_raw_item(item_id, item_json, patch, sources)
    # Stored before building, so an item the builder can't handle still has its raw data to look at.
    await db.upsert_raw_item(raw)
    return raw


def _downloaded_raw_item(item_id: str, item_json: ItemJson, patch: NewPatch, sources: ItemSources) -> RawItem:
    raw = load_raw_item(item_id, patch.patch, sources.build, sources.items, sources.shared, sources.strings,
                        sources.item_data)
    if sources.item_data and not raw.item_data and item_id not in ROLE_QUEST_REWARDS:
        patch_logger.warning(f"[ITEM] [WIKI] [{item_json.name}] Not in Module:ItemData")
    return raw


async def _store_item(item: NewItem, raw: RawItem, session: SafeSession, patch: NewPatch) -> None:
    await _check_item(item, raw, session, patch)
    await db.add_item(item)


async def _check_item(item: NewItem, raw: RawItem, session: SafeSession, patch: NewPatch) -> None:
    """The wiki cross-check, unknown stats and the image, on a first load, a patch and a hotfix."""
    for mismatch in item_wiki_mismatches(item, raw.item_data):
        patch_logger.warning(f"[ITEM] [WIKI] [{item.name}] {mismatch}")
    for name in unknown_stat_fields(raw.cdragon):
        patch_logger.warning(f"[ITEM] [STATS] [{item.name}] Unknown stat field {name}: {raw.cdragon[name]}")
    for failure in await load_item_image(session, item, raw, cdragon_folder(patch)):
        patch_logger.warning(f"[ITEM] [IMAGE] [{item.name}] {failure}")


async def patch_all_items(items: list[ItemEntry], notes: dict, session: SafeSession, patch: NewPatch,
                          old_patch: NewPatch, sources: ItemSources) -> None:
    """Items of the old patch are patched forward, new ones get a first load, missing ones are left behind.
    `notes` are the patch notes' {"changed": {item: [lines]}, ...}, with Data Dragon's names."""
    previous = {item.item_id: item for item in await db.fetch_items_by_patch(old_patch.patch)}
    patch.item_count = len(items)
    _warn_missing_rewards(items)
    await _load_masterwork_border(session, patch, sources)
    for item_id in previous.keys() - {item_id for item_id, _ in items}:
        load_logger.info(f"[ITEM] {previous[item_id].name} ✔ Not in patch {patch.patch} anymore, left behind")

    async def load(entry: ItemEntry) -> None:
        item_id, item_json = entry
        if item_id not in previous:
            await load_item(entry, session, patch, sources)
            return
        item_notes = notes.get("changed", {}).get(item_json.name, [])
        await patch_one_item(entry, previous[item_id], item_notes, session, patch, old_patch, sources)

    await _each_item(items, load, "patch")


async def patch_one_item(entry: ItemEntry, old_item: Item, notes: list[Change], session: SafeSession,
                         patch: NewPatch, old_patch: NewPatch, sources: ItemSources) -> None:
    item_id, item_json = entry
    if await db.exists_item_by_item_id(item_id, patch.patch):
        return
    raw = await _stored_raw_item(item_id, item_json, patch, sources)
    result = patch_item(old_item, await _old_item(old_item, old_patch), raw, item_json, notes)
    if result.unvalidated:
        patch_logger.info(f"[ITEM] [PATCH] [{item_json.name}] unvalidated: {'; '.join(result.unvalidated)}")
    await _store_item(result.item, raw, session, patch)
    load_logger.info(f"[ITEM] {item_json.name} ✔ Patched successfully")


async def hotfix_all_items(items: list[ItemEntry], notes: dict[str, list[Change]], session: SafeSession,
                           patch: Patch, hotfixed_at: datetime, sources: ItemSources) -> int:
    """`notes` are the hotfixes' {item: [lines]}, with Data Dragon's names."""
    current = {item.item_id: item for item in await db.fetch_items_by_patch(patch.patch)}
    await _load_masterwork_border(session, patch, sources)

    async def load(entry: ItemEntry) -> None:
        item_id, item_json = entry
        if item_id not in current:
            patch_logger.warning(f"[ITEM] [HOTFIX] [{item_json.name}] Not in patch {patch.patch}, skipped")
            return
        await hotfix_one_item(entry, current[item_id], notes.get(item_json.name, []), session, patch, hotfixed_at,
                              sources)

    return await _each_item(items, load, "hotfix")


async def hotfix_one_item(entry: ItemEntry, current: Item, notes: list[Change], session: SafeSession, patch: Patch,
                          hotfixed_at: datetime, sources: ItemSources) -> None:
    item_id, item_json = entry
    old_item = await _old_item(current, patch)
    raw = _downloaded_raw_item(item_id, item_json, patch, sources)
    result = patch_item(current, old_item, raw, item_json, unrecorded(notes, current.changes))
    if result.unvalidated:
        patch_logger.info(f"[ITEM] [HOTFIX] [{item_json.name}] unvalidated: {'; '.join(result.unvalidated)}")
    item = result.item
    item.changes = with_hotfix_lines(current.changes, item.changes, hotfixed_at)
    await _check_item(item, raw, session, patch)
    await db.update_item(Item(id=current.id, **item.dict()))
    await db.upsert_raw_item(raw)  # stored last, like a champion's
    load_logger.info(f"[ITEM] {item_json.name} ✔ Hotfixed")


async def _old_item(old_item: NewItem, old_patch: NewPatch) -> LoadedSpell:
    # Rebuilt from the old raw data with today's translator, so a translator change doesn't look like a patch change.
    old_raw = await db.fetch_raw_item(old_item.item_id, old_patch.patch)
    if old_raw is None:
        patch_logger.warning(f"[ITEM] [PATCH] [{old_item.name}] No raw data of the old patch, comparing with the "
                             f"stored values (structure changes stay unseen)")
        return item_from_document(old_item)
    return loaded_item(old_raw)


async def fetch_rune_entries(session: SafeSession, patch_name: str) -> list[RuneEntry]:
    """Data Dragon's five trees; the stat shards come with the sources (CommunityDragon)."""
    return tree_entries(await fetch_rune_trees(session, patch_name))


async def rune_sources(session: SafeSession, version: str, entries: list[RuneEntry],
                       names: NameDictionary = NameDictionary()) -> RuneSources:
    perks, strings = await fetch_perks_bin(session, version), await fetch_strings(session, version)
    wiki_names = {entry.rune_id: names.wiki_name(str(entry.rune_id), entry.name) for entry in entries}
    return RuneSources(build=await fetch_build(session, version), records=perk_records(perks), strings=strings,
                       wiki_pages=await _rune_wiki_pages_or_nothing(session, list(wiki_names.values())),
                       wiki_names=wiki_names, entries=entries + shard_entries(perks, strings),
                       trees=tree_icons(perks, strings))


async def _rune_wiki_pages_or_nothing(session: SafeSession, wiki_names: list[str]) -> dict[str, WikiTemplate] | None:
    # Only the description, cooldown and notes for the editor; runes load without them.
    try:
        return await fetch_rune_wiki_pages(session, wiki_names)
    except (LoadError, RuntimeError, KeyError) as e:
        patch_logger.warning(f"[RUNE] [WIKI] Rune wiki pages not loaded: {e}")
        return None


async def load_all_runes(session: SafeSession, patch: NewPatch, sources: RuneSources) -> None:
    await _load_rune_tree_icons(session, patch, sources)
    await _each_rune(sources.entries, lambda entry: load_rune(entry, session, patch, sources), "load")


async def _load_rune_tree_icons(session: SafeSession, patch: NewPatch, sources: RuneSources) -> None:
    for failure in await load_rune_tree_icons(session, patch, sources.trees, cdragon_folder(patch)):
        patch_logger.warning(f"[RUNE] [IMAGE] [Tree] {failure}")


async def _each_rune(entries: list[RuneEntry], load: Callable[[RuneEntry], Awaitable[None]], action: str) -> int:
    # The wiki pages are already there, only images load per rune. A shard in two rows shares its raw document,
    # so its second row waits for the first instead of racing it on the same key.
    seen: set[int] = set()
    first, repeated = [], []
    for entry in entries:
        (repeated if entry.rune_id in seen else first).append(entry)
        seen.add(entry.rune_id)
    semaphore = asyncio.Semaphore(ITEM_CONCURRENCY)

    async def limited(entry: RuneEntry) -> None:
        async with semaphore:
            await load(entry)

    failed = 0
    for group in (first, repeated):
        results = await asyncio.gather(*(limited(entry) for entry in group), return_exceptions=True)
        for entry, result in zip(group, results):
            if isinstance(result, Exception):
                failed += 1
                _log_error("RUNE", entry.name, result)
                load_logger.error(f"[RUNE] {entry.name} ❌ Failed to {action}")
    return failed


async def load_rune(entry: RuneEntry, session: SafeSession, patch: NewPatch, sources: RuneSources) -> None:
    if await db.exists_rune(entry.rune_id, patch.patch, entry.key[1]):
        return
    raw = await _stored_raw_rune(entry, patch, sources)
    await _store_rune(build_rune(raw, entry), raw, session, patch)
    load_logger.info(f"[RUNE] {entry.name} ✔ Loaded successfully")


async def _stored_raw_rune(entry: RuneEntry, patch: NewPatch, sources: RuneSources) -> RawRune:
    raw = _downloaded_raw_rune(entry, patch, sources)
    # Stored before building, so a rune the builder can't handle still has its raw data to look at.
    await db.upsert_raw_rune(raw)
    return raw


def _downloaded_raw_rune(entry: RuneEntry, patch: NewPatch, sources: RuneSources) -> RawRune:
    wiki_name = None if entry.is_shard else sources.wiki_names.get(entry.rune_id, entry.name)
    raw = load_raw_rune(entry.rune_id, wiki_name, patch.patch, sources.build, sources.records, sources.strings,
                        sources.wiki_pages or {})
    checked = sources.wiki_pages is not None and wiki_name  # without the wiki, one warning for all is enough
    if checked and not raw.wiki_data:
        patch_logger.warning(f"[RUNE] [WIKI] [{entry.name}] No Template:Rune data {wiki_name}")
    if checked and not raw.wiki:
        patch_logger.warning(f"[RUNE] [WIKI] [{entry.name}] No wiki article found")
    return raw


async def _store_rune(rune: NewRune, raw: RawRune, session: SafeSession, patch: NewPatch) -> None:
    await _check_rune(rune, raw, session, patch)
    await db.add_rune(rune)


async def _check_rune(rune: NewRune, raw: RawRune, session: SafeSession, patch: NewPatch) -> None:
    """The wiki cross-check, an unknown shard and the image, on a first load, a patch and a hotfix."""
    for mismatch in rune_wiki_mismatches(rune, raw):
        patch_logger.warning(f"[RUNE] [WIKI] [{rune.name}] {mismatch}")
    if rune.tree_id == SHARD_TREE_ID and unknown_shard(raw):
        patch_logger.warning(f"[RUNE] [STATS] [{rune.name}] Unknown stat shard {raw.cdragon.get('mPerkName')}, "
                             f"its stats need entering by hand: {rune.passive.values}")
    for failure in await load_rune_image(session, rune, raw, cdragon_folder(patch)):
        patch_logger.warning(f"[RUNE] [IMAGE] [{rune.name}] {failure}")


def _rune_key(rune: NewRune) -> tuple[int, int | None]:
    return rune.rune_id, rune.row if rune.tree_id == SHARD_TREE_ID else None


async def patch_all_runes(notes: dict, session: SafeSession, patch: NewPatch, old_patch: NewPatch,
                          sources: RuneSources) -> None:
    """Runes of the old patch are patched forward, new ones get a first load, missing ones are left behind.
    `notes` are the patch notes' {"changed": {rune: [lines]}, ...}, with Data Dragon's names."""
    previous = {_rune_key(rune): rune for rune in await db.fetch_runes_by_patch(old_patch.patch)}
    patch.rune_count = len(sources.entries)
    await _load_rune_tree_icons(session, patch, sources)
    for key in previous.keys() - {entry.key for entry in sources.entries}:
        load_logger.info(f"[RUNE] {previous[key].name} ✔ Not in patch {patch.patch} anymore, left behind")

    async def load(entry: RuneEntry) -> None:
        if entry.key not in previous:
            await load_rune(entry, session, patch, sources)
            return
        rune_notes = notes.get("changed", {}).get(entry.name, [])
        await patch_one_rune(entry, previous[entry.key], rune_notes, session, patch, old_patch, sources)

    await _each_rune(sources.entries, load, "patch")


async def patch_one_rune(entry: RuneEntry, old_rune: Rune, notes: list[Change], session: SafeSession,
                         patch: NewPatch, old_patch: NewPatch, sources: RuneSources) -> None:
    if await db.exists_rune(entry.rune_id, patch.patch, entry.key[1]):
        return
    raw = await _stored_raw_rune(entry, patch, sources)
    result = patch_rune(old_rune, await _old_rune(old_rune, old_patch), raw, entry, notes)
    if result.unvalidated:
        patch_logger.info(f"[RUNE] [PATCH] [{entry.name}] unvalidated: {'; '.join(result.unvalidated)}")
    await _store_rune(result.rune, raw, session, patch)
    load_logger.info(f"[RUNE] {entry.name} ✔ Patched successfully")


async def hotfix_all_runes(entries: list[RuneEntry], notes: dict[str, list[Change]], session: SafeSession,
                           patch: Patch, hotfixed_at: datetime, sources: RuneSources) -> int:
    """`notes` are the hotfixes' {rune: [lines]}, with Data Dragon's names."""
    current = {_rune_key(rune): rune for rune in await db.fetch_runes_by_patch(patch.patch)}
    await _load_rune_tree_icons(session, patch, sources)

    async def load(entry: RuneEntry) -> None:
        if entry.key not in current:
            patch_logger.warning(f"[RUNE] [HOTFIX] [{entry.name}] Not in patch {patch.patch}, skipped")
            return
        await hotfix_one_rune(entry, current[entry.key], notes.get(entry.name, []), session, patch, hotfixed_at,
                              sources)

    return await _each_rune(entries, load, "hotfix")


async def hotfix_one_rune(entry: RuneEntry, current: Rune, notes: list[Change], session: SafeSession, patch: Patch,
                          hotfixed_at: datetime, sources: RuneSources) -> None:
    old_rune = await _old_rune(current, patch)
    raw = _downloaded_raw_rune(entry, patch, sources)
    result = patch_rune(current, old_rune, raw, entry, unrecorded(notes, current.changes))
    if result.unvalidated:
        patch_logger.info(f"[RUNE] [HOTFIX] [{entry.name}] unvalidated: {'; '.join(result.unvalidated)}")
    rune = result.rune
    rune.changes = with_hotfix_lines(current.changes, rune.changes, hotfixed_at)
    await _check_rune(rune, raw, session, patch)
    await db.update_rune(Rune(id=current.id, **rune.dict()))
    await db.upsert_raw_rune(raw)  # stored last, like a champion's
    load_logger.info(f"[RUNE] {entry.name} ✔ Hotfixed")


async def _old_rune(old_rune: NewRune, old_patch: NewPatch) -> LoadedSpell:
    # Rebuilt from the old raw data with today's translator, so a translator change doesn't look like a patch change.
    old_raw = await db.fetch_raw_rune(old_rune.rune_id, old_patch.patch)
    if old_raw is None:
        patch_logger.warning(f"[RUNE] [PATCH] [{old_rune.name}] No raw data of the old patch, comparing with the "
                             f"stored values (structure changes stay unseen)")
        return rune_from_document(old_rune)
    return loaded_rune(old_raw)


async def hotfix_runes(runes: list[RuneEntry], notes: dict[str, list[Change]], session: SafeSession, patch: Patch,
                       hotfix: Hotfix, hotfixed_at: datetime,
                       names: NameDictionary = NameDictionary()) -> tuple[int, int]:
    """All runes on a new build, else only the named ones; their sources are only downloaded when needed.
    Returns how many were hotfixed and how many of them failed."""
    if not hotfix.build_changed and not any(entry.name in notes for entry in runes):
        return 0, 0
    sources = await rune_sources(session, cdragon_folder(patch), runes, names)
    entries = [entry for entry in sources.entries if hotfix.build_changed or entry.name in notes]
    return len(entries), await hotfix_all_runes(entries, notes, session, patch, hotfixed_at, sources)


def _log_error(type_: str, name: str, error: Exception) -> None:
    if isinstance(error, LoadError):
        patch_logger.error(f"[{type_}] [LOAD] [{name}] ❌ Error {error.code}: {error.reason} — {error.url}")
    else:
        patch_logger.error(f"[{type_}] [LOAD] [{name}] ❌ {type(error).__name__}: {error}", exc_info=error)


def _log_section(message: str) -> None:
    for logger in (patch_logger, load_logger):
        logger.info("-" * 60)
        logger.info(message)
