from fastapi import APIRouter, HTTPException



from src.server.database import (
    fetch_short_items_by_patch,
    fetch_item_by_id,
    update_item
)
from src.server.models.item import ShortItem, Item
from src.server.models.enums import ItemClass, Map

from src.server.models.saved import Saved
from src.server.routes.helpers import get_required_item, save_hand_made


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
async def get_item(item_id: str) -> Item:
    return await get_required_item(item_id)


@admin.put("/")
async def put_item(item: Item) -> Saved[Item]:
    return await save_hand_made(await get_required_item(item.id), item, update_item)
