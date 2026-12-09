from fastapi import APIRouter

from src.server.database import fetch_item_by_id
from src.server.models.enums import Actor
from src.server.simulation.ability_points import check_ability_points
from src.server.simulation.simulation import Simulation
from src.server.simulation.character import Character
from src.server.errors import simulation_failed
from src.server.models.request import ItemRequest, Setup, V1Request, V1Response
from src.server.routes.helpers import (get_required_champion, get_required_item, get_required_rune,
                                       get_required_summonerspell)


router = APIRouter()




@router.post("/v1")
async def v1_simulation(v1_request: V1Request) -> V1Response:
    blue, red = await _load_build(v1_request.blue), await _load_build(v1_request.red)
    try:
        for actor, build in ((Actor.BLUE, blue), (Actor.RED, red)):
            check_ability_points(build["champion"], build["lvl"], build["rank"], actor)
        # Setup hooks see the other champion (Hijack copies its R).
        characters = [Character(**build, require_validated=not v1_request.allow_drafts, opponent=other["champion"])
                      for build, other in ((blue, red), (red, blue))]
        return Simulation(*characters, distance=v1_request.distance).do_combo(v1_request.combo)
    except Exception as error:
        return simulation_failed(v1_request, error)


async def _load_build(setup: Setup) -> dict:
    """Fetches the setup's documents before the simulation runs, so a missing one is a 404, not a failed simulation."""
    return {
        "champion": await get_required_champion(setup.champion_id),
        "lvl": setup.level,
        "rank": setup.ability_points,
        "items": [await get_required_item(id_) if id_ else None for id_ in setup.items],
        "summonerspells": [await get_required_summonerspell(id_) if id_ else None for id_ in setup.summonerspells],
        "runes": [await get_required_rune(id_) for id_ in setup.runes],
    }



@router.post("/item")
async def add_item(item_request: ItemRequest) -> bool:
    items = []
    for item_id in item_request.items:
        item = await fetch_item_by_id(item_id)
        items.append(item)
    item = await fetch_item_by_id(item_request.new_item)

    #TODO Add logic here
    if True:
        return True
    else:
        return False
