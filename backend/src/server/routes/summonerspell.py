from fastapi import APIRouter, HTTPException



from src.server.database import (
    fetch_raw_summonerspell,
    fetch_short_summonerspells_by_patch,
    update_summonerspell
)
from src.server.loader.summonerspell_builder import summonerspell_sources
from src.server.loader.wiki_text import with_texts
from src.server.models.ownership import editor_schema
from src.server.models.raw_source import RawSource
from src.server.models.summonerspell import ShortSummonerspell, Summonerspell
from src.server.models.enums import Map

from src.server.models.saved import Saved
from src.server.routes.helpers import get_required_summonerspell, required_raw, save_hand_made

router = APIRouter()
admin = APIRouter()



@router.get("/all/{patch}")
async def get_summonerspells(patch: str, map: Map | None = None) -> list[ShortSummonerspell]:
    summonerspells = await fetch_short_summonerspells_by_patch(patch, map)
    if not summonerspells:
        raise HTTPException(status_code=404, detail=f"No summonerspells found for patch. {patch} !")
    return summonerspells


@router.get("/{summoner_id}")
async def get_summonerspell(summoner_id: str) -> Summonerspell:
    return await get_required_summonerspell(summoner_id)


@admin.put("/")
async def put_summonerspell(summonerspell: Summonerspell) -> Saved[Summonerspell]:
    return await save_hand_made(await get_required_summonerspell(summonerspell.id), summonerspell,
                                update_summonerspell)


@admin.get("/schema")
async def get_summonerspell_schema() -> dict:
    return editor_schema(Summonerspell)


@admin.get("/{id_}/raw")
async def get_summonerspell_raw(id_: str) -> dict[str, RawSource]:
    summonerspell = await get_required_summonerspell(id_)
    raw = required_raw(await fetch_raw_summonerspell(summonerspell.key, summonerspell.patch), summonerspell)
    return with_texts(summonerspell_sources(raw))
