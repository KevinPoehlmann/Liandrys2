from fastapi import APIRouter, HTTPException



from src.server.database import (
    fetch_patch_by_name,
    fetch_short_runes_by_patch,
    fetch_rune_by_id,
    update_rune
)
from src.server.models.patch import RuneTree
from src.server.models.rune import ShortRune, Rune

from src.server.models.saved import Saved
from src.server.routes.helpers import get_required_rune, save_hand_made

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
async def get_rune(rune_id: str) -> Rune:
    return await get_required_rune(rune_id)


@admin.put("/")
async def put_rune(rune: Rune) -> Saved[Rune]:
    stored = await get_required_rune(rune.id)
    if stored.is_shard:
        raise HTTPException(status_code=409, detail=f"{stored.name} is a stat shard and built by the loader; "
                                                    "add an unknown one to rune_builder.SHARD_STATS instead")
    return await save_hand_made(stored, rune, update_rune)
