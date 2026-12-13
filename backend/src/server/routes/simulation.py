from fastapi import APIRouter

import src.server.database as db

from src.server.models.enums import Actor
from src.server.simulation.ability_points import check_ability_points
from src.server.simulation.equipment import check_equipment
from src.server.simulation.role_quest import check_role_quest
from src.server.simulation.simulation import Simulation
from src.server.simulation.target_dummy import DummyCharacter, check_dummy_actions, target_dummy
from src.server.simulation.character import Character
from src.server.errors import simulation_failed
from src.server.tooltips import ability_tooltips, item_tooltip, rune_tooltip, summonerspell_tooltip
from src.server.models.request import Setup, SetupRequest, SetupResponse, V1Request, V1Response
from src.server.models.tooltip import TooltipRequest, TooltipResponse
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


@router.post("/tooltips")
async def tooltips(tooltip_request: TooltipRequest) -> TooltipResponse:
    """One side's tooltips with the numbers of its build: its abilities, and every item, rune and summoner spell of
    the patch as if it were picked (the pickers show them before they are)."""
    blue, red = await _load_build(tooltip_request.blue), await _load_build(tooltip_request.red)
    patch = tooltip_request.patch
    items, runes = await db.fetch_items_by_patch(patch), await db.fetch_runes_by_patch(patch)
    spells = await db.fetch_summonerspells_by_patch(patch)
    try:
        actors = Simulation(*_characters(tooltip_request, blue, red, strict_scenario=False)).started()
        side = tooltip_request.actor.team
        character, target = actors[side], actors[Actor.RED if side == Actor.BLUE else Actor.BLUE]
        return TooltipResponse(
            abilities=ability_tooltips(character, target),
            items={str(item.id): item_tooltip(character, target, item) for item in items},
            runes={str(rune.id): rune_tooltip(character, target, rune) for rune in runes},
            summonerspells={str(spell.id): summonerspell_tooltip(character, target, spell) for spell in spells})
    except Exception as error:
        return simulation_failed(tooltip_request, error)


def _characters(request: SetupRequest, blue: dict, red: dict, strict_scenario: bool = True) -> list[Character]:
    for actor, build in ((Actor.BLUE, blue), (Actor.RED, red)):
        check_role_quest(build["lvl"], build["items"], build["role_quest"], build["summonerspells"], actor)
        check_equipment(build["champion"], build["lvl"], build["items"], build["role_quest"], build["summonerspells"],
                        actor)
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
