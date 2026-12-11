from fastapi import APIRouter

from src.server.models.enums import Actor
from src.server.simulation.ability_points import check_ability_points
from src.server.simulation.role_quest import check_role_quest
from src.server.simulation.simulation import Simulation
from src.server.simulation.target_dummy import DummyCharacter, check_dummy_actions, target_dummy
from src.server.simulation.character import Character
from src.server.errors import simulation_failed
from src.server.models.request import Setup, SetupRequest, SetupResponse, V1Request, V1Response
from src.server.routes.helpers import (get_required_champion, get_required_item, get_required_rune,
                                       get_required_summonerspell)


router = APIRouter()




@router.post("/v1")
async def v1_simulation(v1_request: V1Request) -> V1Response:
    blue, red = await _load_build(v1_request.blue), await _load_build(v1_request.red)
    try:
        check_dummy_actions(v1_request)
        return Simulation(*_characters(v1_request, blue, red), distance=v1_request.distance).do_combo(v1_request.combo)
    except Exception as error:
        return simulation_failed(v1_request, error)


@router.post("/setup")
async def setup_info(setup_request: SetupRequest) -> SetupResponse:
    """The stats and the scenario inputs' bounds for the chosen builds, also when a combo can't run with them."""
    blue, red = await _load_build(setup_request.blue), await _load_build(setup_request.red)
    try:
        # Lenient: a value the new build doesn't take any more must not hide the inputs it does take.
        return Simulation(*_characters(setup_request, blue, red, strict_scenario=False)).setup_info()
    except Exception as error:
        return simulation_failed(setup_request, error)


def _characters(request: SetupRequest, blue: dict, red: dict, strict_scenario: bool = True) -> list[Character]:
    for actor, build in ((Actor.BLUE, blue), (Actor.RED, red)):
        check_role_quest(build["lvl"], build["items"], build["role_quest"], actor)
        check_ability_points(build["champion"], build["lvl"], build["rank"], actor)
    # Setup hooks see the other champion (Hijack copies its R).
    return [(DummyCharacter if setup.dummy else Character)(
                **build, require_validated=not request.allow_drafts, opponent=other["champion"],
                strict_scenario=strict_scenario)
            for setup, build, other in ((request.blue, blue, red), (request.red, red, blue))]


async def _load_build(setup: Setup) -> dict:
    """Fetches the setup's documents before the simulation runs, so a missing one is a 404, not a failed simulation."""
    return {
        "champion": target_dummy(setup.dummy) if setup.dummy else await get_required_champion(setup.champion_id),
        "lvl": setup.level,
        "rank": setup.ability_points,
        "items": [await get_required_item(id_) if id_ else None for id_ in setup.items],
        "role_quest": await get_required_item(setup.role_quest) if setup.role_quest else None,
        "summonerspells": [await get_required_summonerspell(id_) if id_ else None for id_ in setup.summonerspells],
        "runes": [await get_required_rune(id_) for id_ in setup.runes],
        "scenario": setup.scenario,
    }
