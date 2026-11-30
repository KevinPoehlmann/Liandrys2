import logging

from fastapi import APIRouter, HTTPException




from src.server.database import (
    fetch_raw_champion,
    fetch_short_champions_by_patch,
    fetch_champion_by_id,
    update_champion
)
from src.server.loader.champion_builder import spell_sources
from src.server.loader.wiki_text import with_texts
from src.server.models.champion import ShortChampion, Champion
from src.server.models.enums import RangeType, ResourceType
from src.server.models.ownership import editor_schema
from src.server.models.raw_source import RawSource
from src.server.models.saved import Saved
from src.server.routes.helpers import get_required_champion, required_raw, save_hand_made

debug_logger = logging.getLogger("liandrys.debug")

router = APIRouter()
admin = APIRouter()


@router.get("/all/{patch}")
async def get_champions(patch: str) -> list[ShortChampion]:
    response = await fetch_short_champions_by_patch(patch)
    if not response:
        raise HTTPException(status_code=404, detail=f"No champions found for patch. {patch} !")
    return response


@router.get("/rangetype/")
async def get_rangeType() -> list[str]:
    response = [e.value for e in RangeType]
    if not response:
        raise HTTPException(status_code=400, detail=f"Something went horribly wrong!")
    return response


@router.get("/resourcetype/")
async def get_resourceType() -> list[str]:
    response = [e.value for e in ResourceType]
    if not response:
        raise HTTPException(status_code=400, detail=f"Something went horribly wrong!")
    return response


@router.get("/{id_}")
async def get_champion_by_id(id_: str) -> Champion:
    return await get_required_champion(id_)


@admin.put("/")
async def put_champion(champion: Champion) -> Saved[Champion]:
    return await save_hand_made(await get_required_champion(champion.id), champion, update_champion)


@admin.get("/schema")
async def get_champion_schema() -> dict:
    return editor_schema(Champion)


@admin.get("/{id_}/raw")
async def get_champion_raw(id_: str) -> dict[str, RawSource]:
    champion = await get_required_champion(id_)
    raw = required_raw(await fetch_raw_champion(champion.champion_id, champion.patch), champion)
    return with_texts(spell_sources(raw))





#------------------Enums--------------------------------------------------