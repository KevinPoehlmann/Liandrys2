from fastapi import APIRouter, Header, HTTPException, Response



from src.server.database import (
    fetch_raw_item,
    fetch_short_items_by_patch,
    fetch_item_by_id,
    fetch_item_versions,
    update_item
)
from src.server.loader.item_builder import item_sources
from src.server.loader.wiki_text import with_texts
from src.server.models.item import ShortItem, Item
from src.server.models.enums import ItemClass, Map
from src.server.models.ownership import editor_schema
from src.server.models.raw_source import RawSource
from src.server.models.saved import Saved, SlotHistory
from src.server.routes.helpers import get_required_item, required_raw, save_hand_made, with_tag
from src.server.routes.patch_history import history_of


router = APIRouter()
admin = APIRouter()



@router.get("/all/{patch}")
async def get_items(patch: str, map: Map | None = None) -> list[ShortItem]:
    items = await fetch_short_items_by_patch(patch, map)
    if not items:
        raise HTTPException(status_code=404, detail=f"No items found for patch: {patch} !")
    return items


@router.get("/itemclass/")
async def get_item_class() -> list[str]:
    response = [e.value for e in ItemClass]
    if not response:
        raise HTTPException(status_code=400, detail=f"Something went horribly wrong!")
    return response


@router.get("/map/")
async def get_map() -> list[dict[str, str]]:
    response = [{"name": e.name, "value": e.value} for e in Map]
    if not response:
        raise HTTPException(status_code=400, detail=f"Something went horribly wrong!")
    return response


@router.get("/{item_id}")
async def get_item(item_id: str, response: Response) -> Item:
    return with_tag(response, await get_required_item(item_id))


@admin.put("/")
async def put_item(item: Item, response: Response, if_match: str | None = Header(None)) -> Saved[Item]:
    return await save_hand_made(await get_required_item(item.id), item, if_match, response, update_item,
                                item_versions)


async def item_versions(item: Item) -> list[Item]:
    return await fetch_item_versions(item.item_id)


@admin.get("/schema")
async def get_item_schema() -> dict:
    return editor_schema(Item)


@admin.get("/{id_}/history")
async def get_item_history(id_: str) -> list[SlotHistory]:
    return await history_of(await get_required_item(id_), item_versions)


@admin.get("/{id_}/raw")
async def get_item_raw(id_: str) -> dict[str, RawSource]:
    item = await get_required_item(id_)
    return with_texts(item_sources(required_raw(await fetch_raw_item(item.item_id, item.patch), item)))
