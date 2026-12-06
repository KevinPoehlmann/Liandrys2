from fastapi import APIRouter, Header, HTTPException, Response



from src.server.database import (
    fetch_raw_summonerspell,
    fetch_short_summonerspells_by_patch,
    fetch_summonerspell_versions,
    update_summonerspell
)
from src.server.loader.summonerspell_builder import summonerspell_sources
from src.server.loader.wiki_text import with_texts
from src.server.models.ownership import editor_schema
from src.server.models.raw_source import RawSource
from src.server.models.summonerspell import ShortSummonerspell, Summonerspell
from src.server.models.enums import Map

from src.server.models.saved import Saved, SlotHistory
from src.server.routes.helpers import get_required_summonerspell, required_raw, save_hand_made, with_tag
from src.server.routes.patch_history import history_of

router = APIRouter()
admin = APIRouter()



@router.get("/all/{patch}")
async def get_summonerspells(patch: str, map: Map | None = None) -> list[ShortSummonerspell]:
    summonerspells = await fetch_short_summonerspells_by_patch(patch, map)
    if not summonerspells:
        raise HTTPException(status_code=404, detail=f"No summonerspells found for patch. {patch} !")
    return summonerspells


@router.get("/{summoner_id}")
async def get_summonerspell(summoner_id: str, response: Response) -> Summonerspell:
    return with_tag(response, await get_required_summonerspell(summoner_id))


@admin.put("/")
async def put_summonerspell(summonerspell: Summonerspell, response: Response,
                            if_match: str | None = Header(None)) -> Saved[Summonerspell]:
    return await save_hand_made(await get_required_summonerspell(summonerspell.id), summonerspell, if_match,
                                response, update_summonerspell, summonerspell_versions)


async def summonerspell_versions(summonerspell: Summonerspell) -> list[Summonerspell]:
    return await fetch_summonerspell_versions(summonerspell.key)


@admin.get("/schema")
async def get_summonerspell_schema() -> dict:
    return editor_schema(Summonerspell)


@admin.get("/{id_}/history")
async def get_summonerspell_history(id_: str) -> list[SlotHistory]:
    return await history_of(await get_required_summonerspell(id_), summonerspell_versions)


@admin.get("/{id_}/raw")
async def get_summonerspell_raw(id_: str) -> dict[str, RawSource]:
    summonerspell = await get_required_summonerspell(id_)
    raw = required_raw(await fetch_raw_summonerspell(summonerspell.key, summonerspell.patch), summonerspell)
    return with_texts(summonerspell_sources(raw))
