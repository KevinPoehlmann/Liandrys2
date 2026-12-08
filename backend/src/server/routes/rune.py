from fastapi import APIRouter, Header, HTTPException, Response



from src.server.database import (
    fetch_patch_by_name,
    fetch_raw_rune,
    fetch_short_runes_by_patch,
    fetch_rune_by_id,
    fetch_rune_versions,
    update_rune
)
from src.server.loader.rune_builder import rune_sources
from src.server.loader.wiki_text import with_texts
from src.server.models.ownership import editor_schema
from src.server.models.patch import RuneTree
from src.server.models.raw_source import RawSource
from src.server.models.rune import ShortRune, Rune

from src.server.models.saved import Saved, SlotHistory
from src.server.routes.helpers import get_required_rune, required_raw, save_hand_made, with_tag
from src.server.routes.patch_history import history_of

router = APIRouter()
admin = APIRouter()



@router.get("/all/{patch}")
async def get_runes(patch: str) -> list[ShortRune]:
    runes = await fetch_short_runes_by_patch(patch)
    if not runes:
        raise HTTPException(status_code=404, detail=f"No runes found for patch. {patch} !")
    return runes


@router.get("/trees/{patch}")
async def get_trees(patch: str) -> dict[int, RuneTree]:
    document = await fetch_patch_by_name(patch)
    if document is None:
        raise HTTPException(status_code=404, detail=f"Patch {patch} not found!")
    return document.rune_trees


@router.get("/{rune_id}")
async def get_rune(rune_id: str, response: Response) -> Rune:
    return with_tag(response, await get_required_rune(rune_id))


@admin.put("/")
async def put_rune(rune: Rune, response: Response, if_match: str | None = Header(None)) -> Saved[Rune]:
    stored = await get_required_rune(rune.id)
    if stored.is_shard:
        raise HTTPException(status_code=409, detail=f"{stored.name} is a stat shard and built by the loader; "
                                                    "add an unknown one to rune_builder.SHARD_STATS instead")
    return await save_hand_made(get_required_rune, rune, if_match, response, update_rune, rune_versions)


async def rune_versions(rune: Rune) -> list[Rune]:
    # Only the stat shards need their row (one document per row); a tree rune keeps its identity when Riot moves it.
    return await fetch_rune_versions(rune.rune_id, rune.row if rune.is_shard else None)


@admin.get("/schema")
async def get_rune_schema() -> dict:
    return editor_schema(Rune)


@admin.get("/{id_}/history")
async def get_rune_history(id_: str) -> list[SlotHistory]:
    return await history_of(await get_required_rune(id_), rune_versions)


@admin.get("/{id_}/raw")
async def get_rune_raw(id_: str) -> dict[str, RawSource]:
    rune = await get_required_rune(id_)
    return with_texts(rune_sources(required_raw(await fetch_raw_rune(rune.rune_id, rune.patch), rune)))
