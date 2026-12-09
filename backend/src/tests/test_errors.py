import asyncio
import json
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.server import errors
from src.server.models.rule import Rule
from src.server.models.rune import Rune
from src.server.models.summonerspell import Summonerspell
from src.server.routes import simulation


def send(app: FastAPI, method: str, url: str, **kwargs):
    async def run():
        # Without raise_app_exceptions=False the test would get the re-raised exception instead of the response.
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, url, **kwargs)
    return asyncio.run(run())


@pytest.fixture
def loggers(monkeypatch) -> dict[str, Mock]:
    mocks = {"sim": Mock(), "alert": Mock()}
    monkeypatch.setattr(errors, "sim_logger", mocks["sim"])
    monkeypatch.setattr(errors, "alert_logger", mocks["alert"])
    return mocks


def load_group(folder: str, model):
    def _load(name: str):
        with open(f"src/tests/static/test_group/{folder}/{name}.json", encoding="utf-8") as f:
            return model.parse_obj(json.load(f))
    return _load


@pytest.fixture
def simulate(monkeypatch, load_champion, load_item):
    """Posts a combo for Vayne against Darius; the ids of items, runes and summoner spells are their fixture file names."""
    def _simulate(combo: list[dict], attacker=None, level=6, blue: dict | None = None, **request):
        champions = {"vayne": attacker or load_champion("vayne"), "darius": load_champion("darius")}
        monkeypatch.setattr(simulation, "get_required_champion", AsyncMock(side_effect=lambda id_: champions[id_]))
        monkeypatch.setattr(simulation, "get_required_item", AsyncMock(side_effect=load_item))
        monkeypatch.setattr(simulation, "get_required_rune", AsyncMock(side_effect=load_group("runes", Rune)))
        monkeypatch.setattr(simulation, "get_required_summonerspell",
                            AsyncMock(side_effect=load_group("summonerspells", Summonerspell)))
        app = FastAPI()
        errors.add_error_handlers(app)
        app.include_router(simulation.router, prefix="/simulation")
        rank = {"q": 1, "w": 1, "e": 1, "r": 1}
        body = {"blue": {"champion_id": "vayne", "level": level, "ability_points": rank} | (blue or {}),
                "red": {"champion_id": "darius", "level": 6, "ability_points": rank},
                "combo": combo} | request
        return send(app, "POST", "/simulation/v1", json=body)
    return _simulate


def action(slot: str) -> dict:
    return {"actor": "blue", "target": "red", "action_type": slot}


class TestSimulationRoute:
    def test_a_working_combo_is_unchanged(self, simulate, loggers):
        response = simulate([action("ba")])

        assert response.status_code == 200
        assert response.json()["damage"] > 0
        loggers["sim"].error.assert_not_called()

    @pytest.mark.parametrize("level", [0, 21])
    def test_a_level_outside_1_to_20_is_rejected(self, simulate, loggers, level):
        response = simulate([action("ba")], level=level)

        assert response.status_code == 422
        loggers["sim"].error.assert_not_called()

    def test_an_impossible_combo_is_a_client_error(self, simulate, loggers):
        response = simulate([action("ba"), action("i1")])

        body = response.json()
        assert response.status_code == 400
        assert body["code"] == "invalid_combo"
        assert "Vayne has nothing in slot i1" in body["detail"] and "action #1" in body["detail"]

    def test_unlearnable_ability_points_are_a_client_error(self, simulate, loggers):
        response = simulate([action("ba")], level=5, blue={"ability_points": {"q": 1, "w": 1, "e": 1, "r": 1}})

        body = response.json()
        assert response.status_code == 400
        assert body["code"] == "invalid_combo"
        assert "R rank 1 needs level 6, not 5" in body["detail"] and "by blue" in body["detail"]

    def test_broken_data_names_champion_and_rule(self, simulate, loggers, load_champion):
        vayne = load_champion("vayne")
        vayne.passive.rules.append(Rule.parse_obj({"trigger": "on_start", "delay": "1", "actions": [{"type_": "Damage", "props": {
            "target": "target", "amount": "unknown_variable", "dmg_sub_type": "True"}}]}))

        body = simulate([action("ba")], attacker=vayne).json()

        assert body["code"] == "invalid_data"
        assert f"Vayne passive 'passive', rule {len(vayne.passive.rules)}" in body["detail"]

    def test_a_missing_ability_is_not_entered(self, simulate, loggers, load_champion):
        vayne = load_champion("vayne")
        vayne.q.stages = []

        response = simulate([action("q")], attacker=vayne)

        assert response.status_code == 501
        assert response.json()["code"] == "not_entered"
        assert "Vayne Q is not entered yet" in response.json()["detail"]

    def test_the_failed_request_is_logged_for_replaying(self, simulate, loggers):
        body = simulate([action("i1")]).json()

        message = loggers["sim"].error.call_args.args[0]
        assert body["error_id"] in message
        assert '"action_type": "i1"' in message and '"champion_id": "vayne"' in message
        assert loggers["sim"].error.call_args.kwargs["exc_info"] is not None


def origins(response) -> set[str]:
    return {result["origin"]["name"] for event in response.json()["effect_list"] for result in event["result"]}


def first_effect_tick(response) -> int:
    return min(event["tick"] for event in response.json()["effect_list"] if event["result"])


class TestSimulationSetup:
    def test_an_item_keeps_its_slot_behind_empty_ones(self, simulate, loggers):
        response = simulate([action("i3")], blue={"items": [None, None, "hextech_gunblade"]})

        assert response.status_code == 200
        assert "Hextech Gunblade" in origins(response)

    def test_a_summoner_spell_keeps_its_slot(self, simulate, loggers):
        response = simulate([action("s2")], blue={"summonerspells": [None, "ignite"]})

        assert response.status_code == 200
        assert "Ignite" in origins(response)

    def test_runes_reach_the_simulation(self, simulate, loggers):
        without = simulate([action("ba")]).json()["damage"]
        with_shards = simulate([action("ba")], blue={"runes": ["adaptive_force_offense", "adaptive_force_flex"]}).json()["damage"]

        assert with_shards > without

    def test_a_longer_distance_delays_the_projectile(self, simulate, loggers):
        near = first_effect_tick(simulate([action("ba")], distance=100))
        far = first_effect_tick(simulate([action("ba")], distance=550))

        assert far > near

    def test_drafts_run_only_when_allowed(self, simulate, loggers, load_champion):
        vayne = load_champion("vayne")
        vayne.q.validated = False

        assert simulate([action("q")], attacker=vayne).json()["code"] == "not_entered"
        assert simulate([action("q")], attacker=vayne, allow_drafts=True).status_code == 200

    def test_more_than_six_items_are_rejected(self, simulate, loggers):
        response = simulate([action("ba")], blue={"items": [None] * 7})

        assert response.status_code == 422


class TestUnexpectedErrors:
    def test_any_route_error_gets_an_id_and_a_logged_traceback(self, loggers):
        app = FastAPI()
        errors.add_error_handlers(app)

        @app.get("/broken")
        async def broken():
            raise RuntimeError("database fell over")

        response = send(app, "GET", "/broken")

        body = response.json()
        assert response.status_code == 500
        assert body["code"] == "internal"
        assert body["error_id"] in loggers["alert"].error.call_args.args[0]
        assert isinstance(loggers["alert"].error.call_args.kwargs["exc_info"], RuntimeError)
