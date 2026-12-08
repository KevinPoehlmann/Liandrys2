import asyncio
from typing import Awaitable, Callable, TypeVar

from bson.errors import InvalidId
from fastapi import HTTPException, Response
from pydantic import BaseModel

from src.server.database import (count_outdated_documents, fetch_champion_by_id, fetch_item_by_id,
                                 fetch_patch_by_name, fetch_rune_by_id, fetch_summonerspell_by_id)
from src.server.loader.patchloader import patch_load_lock
from src.server.models.champion import Champion
from src.server.models.item import Item
from src.server.models.ownership import Model, hand_made_tag, with_hand_made
from src.server.models.rune import Rune
from src.server.models.saved import Saved
from src.server.models.summonerspell import Summonerspell
from src.server.routes.patch_history import CHAMPION_SLOTS, copy_forward, live_versions
from src.server.simulation.data_checks import check, container_inputs
from src.server.simulation.formula import is_reserved


Raw = TypeVar("Raw", bound=BaseModel)

# Saves wait for each other instead of failing; each one also holds the load lock, so no load or migration starts
# while it runs.
save_lock = asyncio.Lock()


async def reject_preview(patch: str) -> None:
    # Every PBE build and the release replace the preview, so hand-made changes there would be lost.
    found = await fetch_patch_by_name(patch)
    if found and found.preview:
        raise HTTPException(status_code=409,
                            detail=f"Patch {patch} is a PBE preview and read-only, edit the live patch instead")


def reject_while_loading() -> None:
    # A load reads every document of its patch at the start and writes each whole later, so an edit meanwhile is lost.
    if patch_load_lock.locked():
        raise HTTPException(status_code=409, detail="A patch load or migration is running, save again when it is done")


async def reject_while_outdated() -> None:
    # An outdated document reads with today's defaults; saving would store them, and the migration would then skip
    # the fields as already set, so the old meaning (e.g. a damage block's against_trigger) would be lost.
    if outdated := {kind: count for kind, count in (await count_outdated_documents()).items() if count}:
        raise HTTPException(status_code=409, detail="Documents wait for a migration, run it on the admin page first: "
                                                    + ", ".join(f"{count} {kind}" for kind, count in outdated.items()))


def reject_stale(stored: Model, if_match: str | None) -> None:
    if if_match is None:
        raise HTTPException(status_code=428, detail="Send the loaded document's ETag as If-Match")
    if if_match != hand_made_tag(stored):
        raise HTTPException(status_code=412, detail="Saved elsewhere since you loaded it (another tab or an AI draft). "
                                                    "Reload the page, then redo your changes")


def with_tag(response: Response, document: Model) -> Model:
    response.headers["ETag"] = hand_made_tag(document)
    return document


def reject_reserved_inputs(document: Model) -> None:
    clashes = [f"{container.name}: {input_.name}" for container in document.containers
               for input_ in container_inputs(container) if is_reserved(input_.name)]
    if clashes:
        raise HTTPException(status_code=422, detail="Input names that hide a formula variable or function: "
                                                    + ", ".join(clashes))


def reject_unclear_keys(document: Model) -> None:
    # Slots, ETag and copy forward find an extra ability by its key, so a repeated one or a slot name would hide one.
    keys = [extra.key for extra in getattr(document, "extra_abilities", [])]
    if clashes := sorted({key for key in keys if keys.count(key) > 1 or key in CHAMPION_SLOTS}):
        raise HTTPException(status_code=422, detail="Extra ability keys must be unique and not a slot name "
                                                    f"({', '.join(CHAMPION_SLOTS)}): " + ", ".join(clashes))


def as_read_back(document: Model) -> Model:
    # Pydantic 1 doesn't validate defaults (an Input's `default = 0` stays an int, reads back as 0.0), and the ETag
    # hashes the JSON, so the answer's tag must come from the form a later GET reads.
    return type(document).parse_obj(document.dict(by_alias=True))


async def save_hand_made(stored_by_id: Callable[[str], Awaitable[Model]], sent: Model, if_match: str | None,
                         response: Response, update: Callable[[Model], Awaitable],
                         versions: Callable[[Model], Awaitable[list[Model]]],
                         load_part: Callable[[Model], Awaitable[None]] | None = None) -> Saved[Model]:
    """Saves the request's hand-made part onto the stored document; the stored patch decides about the preview.
    `if_match` is the ETag the client loaded, `response` gets the saved document's.
    `versions` gives the document in every patch, for copying the save forward (`patch_history.copy_forward`).
    `load_part` fills loader data that depends on a hand-made choice (an extra ability's spell) at once.
    The stored document is read under the locks, so the ETag check and the write see the same state."""
    async with save_lock:
        reject_while_loading()
        async with patch_load_lock:
            await reject_while_outdated()
            return await _save(await stored_by_id(sent.id), sent, if_match, response, update, versions, load_part)


async def _save(stored: Model, sent: Model, if_match: str | None, response: Response,
                update: Callable[[Model], Awaitable], versions: Callable[[Model], Awaitable[list[Model]]],
                load_part: Callable[[Model], Awaitable[None]] | None) -> Saved[Model]:
    await reject_preview(stored.patch)
    reject_stale(stored, if_match)
    reject_unclear_keys(sent)
    merged = with_hand_made(stored, sent)
    if load_part:
        await load_part(merged)
    reject_reserved_inputs(merged)
    found = check(stored, merged)
    if found.errors:
        raise HTTPException(status_code=422, detail="The simulation fails with this data: " + " | ".join(found.errors))
    merged.refresh_validated()
    merged = as_read_back(merged)
    if (await update(merged)).matched_count == 0:  # deleted since it was read
        raise HTTPException(status_code=404, detail=f"Not found anymore: {stored.id}")
    with_tag(response, merged)
    copied, not_copied = await copy_forward(stored, merged, await live_versions(await versions(stored)), update,
                                            load_part)
    return Saved(document=merged, warnings=found.warnings + not_copied, copied=copied)


def required_raw(raw: Raw | None, document: Model) -> Raw:
    if raw is None:
        raise HTTPException(status_code=404, detail=f"No raw data for {document.name} in patch {document.patch}")
    return raw


async def required(fetch: Callable[[str], Awaitable[Model | None]], id_: str, kind: str) -> Model:
    try:
        found = await fetch(id_)
    except InvalidId:  # also a path without its trailing slash (/champion/rangetype) lands on /{id_}
        found = None
    if not found:
        raise HTTPException(status_code=404, detail=f"{kind} not found: {id_}")
    return found


async def get_required_champion(id_: str) -> Champion:
    return await required(fetch_champion_by_id, id_, "Champion")


async def get_required_item(id_: str) -> Item:
    return await required(fetch_item_by_id, id_, "Item")


async def get_required_rune(id_: str) -> Rune:
    return await required(fetch_rune_by_id, id_, "Rune")


async def get_required_summonerspell(id_: str) -> Summonerspell:
    return await required(fetch_summonerspell_by_id, id_, "Summoner Spell")