from typing import Awaitable, Callable, TypeVar

from fastapi import HTTPException, Response
from pydantic import BaseModel

from src.server.database import (fetch_champion_by_id, fetch_item_by_id, fetch_patch_by_name, fetch_rune_by_id,
                                 fetch_summonerspell_by_id)
from src.server.loader.patchloader import patch_load_lock
from src.server.models.champion import Champion
from src.server.models.item import Item
from src.server.models.ownership import Model, hand_made_tag, with_hand_made
from src.server.models.rune import Rune
from src.server.models.saved import Saved
from src.server.models.summonerspell import Summonerspell
from src.server.routes.patch_history import copy_forward, live_versions
from src.server.simulation.data_checks import check, container_inputs
from src.server.simulation.formula import is_reserved


Raw = TypeVar("Raw", bound=BaseModel)


async def reject_preview(patch: str) -> None:
    # Every PBE build and the release replace the preview, so hand-made changes there would be lost.
    found = await fetch_patch_by_name(patch)
    if found and found.preview:
        raise HTTPException(status_code=409,
                            detail=f"Patch {patch} is a PBE preview and read-only, edit the live patch instead")


def reject_while_loading() -> None:
    # A load reads every document of its patch at the start and writes each whole later, so an edit meanwhile is lost.
    if patch_load_lock.locked():
        raise HTTPException(status_code=409, detail="A patch load is running, save again when it is done")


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


async def save_hand_made(stored: Model, sent: Model, if_match: str | None, response: Response,
                         update: Callable[[Model], Awaitable], versions: Callable[[Model], Awaitable[list[Model]]],
                         load_part: Callable[[Model], Awaitable[None]] | None = None) -> Saved[Model]:
    """Saves the request's hand-made part onto the stored document; the stored patch decides about the preview.
    `if_match` is the ETag the client loaded, `response` gets the saved document's.
    `versions` gives the document in every patch, for copying the save forward (`patch_history.copy_forward`).
    `load_part` fills loader data that depends on a hand-made choice (an extra ability's spell) at once."""
    reject_while_loading()
    await reject_preview(stored.patch)
    reject_stale(stored, if_match)
    merged = with_hand_made(stored, sent)
    if load_part:
        await load_part(merged)
    reject_reserved_inputs(merged)
    found = check(stored, merged)
    if found.errors:
        raise HTTPException(status_code=422, detail="The simulation fails with this data: " + " | ".join(found.errors))
    merged.refresh_validated()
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


async def get_required_champion(id_: str) -> Champion:
    champion = await fetch_champion_by_id(id_)
    if not champion:
        raise HTTPException(status_code=404, detail=f"Champion not found: {id_}")
    return champion

async def get_required_item(id_: str) -> Item:
    item = await fetch_item_by_id(id_)
    if not item:
        raise HTTPException(status_code=404, detail=f"Item not found: {id_}")
    return item

async def get_required_rune(id_: str) -> Rune:
    # Assuming a function fetch_rune_by_id exists
    rune = await fetch_rune_by_id(id_)
    if not rune:
        raise HTTPException(status_code=404, detail=f"Rune not found: {id_}")
    return rune

async def get_required_summonerspell(id_: str) -> Summonerspell:
    # Assuming a function fetch_summonerspell_by_id exists
    summonerspell = await fetch_summonerspell_by_id(id_)
    if not summonerspell:
        raise HTTPException(status_code=404, detail=f"Summoner Spell not found: {id_}")
    return summonerspell