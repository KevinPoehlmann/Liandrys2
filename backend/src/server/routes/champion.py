import logging

from fastapi import APIRouter, Header, HTTPException, Response




from src.server.database import (
    fetch_raw_champion,
    fetch_short_champions_by_patch,
    fetch_champion_by_id,
    fetch_champion_versions,
    update_champion
)
from src.server.loader.champion_builder import (SLOTS, add_missing_values, apply_loader_part, extra_slots,
                                                loaded_spells, spell_choices, spell_sources)
from src.server.loader.wiki_text import with_texts
from src.server.models.champion import ShortChampion, Champion
from src.server.models.enums import RangeType, ResourceType
from src.server.models.ownership import editor_schema
from src.server.models.raw_source import RawSource, SpellChoice
from src.server.models.saved import Saved, SlotHistory
from src.server.routes.helpers import get_required_champion, required_raw, save_hand_made, with_tag
from src.server.routes.patch_history import history_of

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
async def get_champion_by_id(id_: str, response: Response) -> Champion:
    return with_tag(response, await get_required_champion(id_))


@admin.put("/")
async def put_champion(champion: Champion, response: Response,
                       if_match: str | None = Header(None)) -> Saved[Champion]:
    return await save_hand_made(await get_required_champion(champion.id), champion, if_match, response,
                                update_champion, champion_versions, load_extra_spells)


async def champion_versions(champion: Champion) -> list[Champion]:
    return await fetch_champion_versions(champion.champion_id)


async def load_extra_spells(champion: Champion) -> None:
    """A newly picked spell brings its name, tooltip and values with the save, not only with the next patch, and
    the values of other slots that read it (Elise R reads her spider E) resolve with it."""
    if not any(extra.spell for extra in champion.extra_abilities):
        return
    raw = required_raw(await fetch_raw_champion(champion.champion_id, champion.patch), champion)
    spells = loaded_spells(raw, {slot: getattr(champion, slot).maxrank for slot in SLOTS}, champion.extra_abilities)
    extras = {slot: spells[slot] for slot in extra_slots(champion) if slot in spells}
    if missing := [extra.spell for slot, extra in zip(extra_slots(champion), champion.extra_abilities)
                   if extra.spell and slot not in extras]:
        raise HTTPException(status_code=422, detail=f"Spells not in the raw data: {', '.join(missing)}")
    apply_loader_part(champion, extras)
    add_missing_values(champion, spells)


@admin.get("/schema")
async def get_champion_schema() -> dict:
    return editor_schema(Champion)


@admin.get("/{id_}/raw")
async def get_champion_raw(id_: str) -> dict[str, RawSource]:
    champion = await get_required_champion(id_)
    raw = required_raw(await fetch_raw_champion(champion.champion_id, champion.patch), champion)
    return with_texts(spell_sources(raw, champion.extra_abilities))


@admin.get("/{id_}/history")
async def get_champion_history(id_: str) -> list[SlotHistory]:
    return await history_of(await get_required_champion(id_), champion_versions)


@admin.get("/{id_}/spells")
async def get_champion_spell_choices(id_: str) -> list[SpellChoice]:
    champion = await get_required_champion(id_)
    return spell_choices(required_raw(await fetch_raw_champion(champion.champion_id, champion.patch), champion))





#------------------Enums--------------------------------------------------