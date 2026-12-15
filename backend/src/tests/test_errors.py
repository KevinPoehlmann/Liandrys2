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
from src.server.simulation.exceptions import ComboError
from src.server.simulation.simulation import Simulation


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
    """Posts a combo for Vayne against Darius; the ids of items, runes and summoner spells are their fixture file names,
    `documents` replaces some of them by id. `url` "/simulation/setup" asks for the setup panel's values instead."""
    def _simulate(combo: list[dict], attacker=None, level=6, blue: dict | None = None, documents: dict | None = None,
                  url="/simulation/v1", red: dict | None = None, **request):
        champions = {"vayne": attacker or load_champion("vayne"), "darius": load_champion("darius")}
        def fetch(load):
            return AsyncMock(side_effect=lambda id_: (documents or {}).get(id_) or load(id_))
        monkeypatch.setattr(simulation, "get_required_champion", AsyncMock(side_effect=lambda id_: champions[id_]))
        monkeypatch.setattr(simulation, "get_required_item", fetch(load_item))
        monkeypatch.setattr(simulation, "get_required_rune", fetch(load_group("runes", Rune)))
        monkeypatch.setattr(simulation, "get_required_summonerspell", fetch(load_group("summonerspells", Summonerspell)))
        app = FastAPI()
        errors.add_error_handlers(app)
        app.include_router(simulation.router, prefix="/simulation")
        rank = {"q": 1, "w": 1, "e": 1, "r": 1}
        body = {"blue": {"champion_id": "vayne", "level": level, "ability_points": rank} | (blue or {}),
                "red": red or {"champion_id": "darius", "level": 6, "ability_points": rank},
                "combo": combo} | request
        return send(app, "POST", url, json=body)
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
        assert body["detail"] == "At action #1 (i1) by blue: Vayne has nothing in slot i1"
        assert (body["action_index"], body["actor"]) == (1, "blue")

    def test_unlearnable_ability_points_are_a_client_error(self, simulate, loggers):
        response = simulate([action("ba")], level=5, blue={"ability_points": {"q": 1, "w": 1, "e": 1, "r": 1}})

        body = response.json()
        assert response.status_code == 400
        assert body["code"] == "invalid_combo"
        assert body["detail"] == "By blue: R rank 1 needs level 6, not 5" and body["actor"] == "blue"

    def test_broken_data_names_champion_and_rule(self, simulate, loggers, load_champion):
        vayne = load_champion("vayne")
        vayne.passive.rules.append(Rule.parse_obj({"trigger": "on_start", "delay": "1", "actions": [{"type_": "Damage", "props": {
            "target": "target", "amount": "unknown_variable", "dmg_sub_type": "True"}}]}))

        body = simulate([action("ba")], attacker=vayne).json()

        assert body["code"] == "invalid_data"
        assert f"Vayne passive 'passive', rule {len(vayne.passive.rules)}" in body["detail"]
        assert body["origin"] == {"kind": "passive", "name": "passive", "buff": None}
        assert "tick" not in body["detail"] and "SimulationError" not in body["detail"]

    def test_a_missing_ability_is_not_entered(self, simulate, loggers, load_champion):
        vayne = load_champion("vayne")
        vayne.q.stages = []

        response = simulate([action("q")], attacker=vayne)

        assert response.status_code == 501
        assert response.json()["code"] == "not_entered"
        assert "Vayne Q is not entered yet" in response.json()["detail"]

    def test_an_internal_error_hides_its_text_but_logs_it(self, simulate, loggers, monkeypatch):
        monkeypatch.setattr(simulation.Simulation, "do_combo", Mock(side_effect=KeyError("secret internals")))

        response = simulate([action("ba")])

        body = response.json()
        assert (response.status_code, body["code"], body["detail"]) == (500, "internal", "Unexpected error")
        assert "secret internals" in loggers["sim"].error.call_args.args[0]

    def test_the_failed_request_is_logged_for_replaying(self, simulate, loggers):
        body = simulate([action("i1")]).json()

        message = loggers["sim"].error.call_args.args[0]
        assert body["error_id"] in message
        assert '"action_type": "i1"' in message and '"champion_id": "vayne"' in message
        assert loggers["sim"].error.call_args.kwargs["exc_info"] is not None


def origins(response) -> set[str]:
    return origins_of(response.json())


def origins_of(body: dict) -> set[str]:
    return {result["origin"]["name"] for event in body["effect_list"] for result in event["result"] if result["origin"]}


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

    def test_the_scenario_reaches_the_simulation(self, simulate, loggers):
        def stuns(terrain: int) -> int:
            statuses = simulate([action("e")], blue={"scenario": {"terrain": terrain}}).json()["statuses"]
            return sum(status["type_"] == "Stun" for status in statuses)

        assert (stuns(0), stuns(1)) == (0, 1)  # Condemn stuns only against a wall

    def test_the_setup_gives_stats_and_inputs(self, simulate, loggers):
        response = simulate([], url="/simulation/setup")

        assert response.status_code == 200
        assert [entry["name"] for entry in response.json()["blue"]["inputs"]] == ["terrain"]
        assert response.json()["red"]["stats"]["ad"] > 0

    def test_the_setup_answers_where_the_simulation_refuses_a_value(self, simulate, loggers):
        out_of_bounds = {"scenario": {"terrain": 5}}

        assert simulate([], blue=out_of_bounds).status_code == 400
        assert simulate([], blue=out_of_bounds, url="/simulation/setup").json()["blue"]["inputs"][0]["max"] == 1

    def test_a_longer_distance_delays_the_projectile(self, simulate, loggers):
        near = first_effect_tick(simulate([action("ba")], distance=100))
        far = first_effect_tick(simulate([action("ba")], distance=550))

        assert far > near

    def test_drafts_run_only_when_allowed(self, simulate, loggers, load_champion):
        vayne = load_champion("vayne")
        vayne.q.validated = False

        assert simulate([action("q")], attacker=vayne).json()["code"] == "not_entered"
        assert simulate([action("q")], attacker=vayne, allow_drafts=True).status_code == 200

    def test_a_working_build_has_no_warnings(self, simulate, loggers):
        assert simulate([action("ba")], blue={"runes": ["conqueror"]}).json()["warnings"] == []

    def test_an_unvalidated_rune_is_left_out_with_a_warning(self, simulate, loggers):
        shard = load_group("runes", Rune)("adaptive_force_offense")
        shard.passive.validated = False
        build = {"runes": ["adaptive_force_offense"]}

        without = simulate([action("ba")]).json()
        left_out = simulate([action("ba")], blue=build, documents={"adaptive_force_offense": shard}).json()
        draft = simulate([action("ba")], blue=build, documents={"adaptive_force_offense": shard}, allow_drafts=True).json()

        assert left_out["damage"] == without["damage"] < draft["damage"]
        warning = left_out["warnings"][0]
        assert (warning["actor"], warning["origin"]["kind"], warning["origin"]["name"]) == ("blue", "rune", shard.name)
        assert warning["message"].endswith("is not validated yet and was left out")
        assert draft["warnings"][0]["message"].endswith("ran as a draft")

    def test_an_unvalidated_abilitys_own_rules_stay_out_without_a_cast(self, simulate, loggers, load_champion):
        vayne = load_champion("vayne")
        vayne.w.validated = False  # Silver Bolts: a rule on W itself, triggered by attacks
        attacks = [action("ba")] * 3

        left_out = simulate(attacks, attacker=vayne).json()
        draft = simulate(attacks, attacker=vayne, allow_drafts=True).json()

        assert "W" not in origins_of(left_out) and "W" in origins_of(draft)
        assert [warning["message"] for warning in left_out["warnings"]] == [
            "Vayne ability 'W' is not validated yet and was left out"]

    def test_more_than_seven_items_are_rejected(self, simulate, loggers):
        response = simulate([action("ba")], blue={"items": [None] * 8})

        assert response.status_code == 422

    def test_level_19_without_the_top_lane_reward_is_a_client_error(self, simulate, loggers):
        response = simulate([action("ba")], level=19)

        body = response.json()
        assert response.status_code == 400
        assert body["code"] == "invalid_combo"
        assert body["detail"] == "By blue: Level 19 needs the top lane quest's reward (level cap 18)"

    def test_the_shops_rules_are_a_client_error(self, simulate, loggers, load_item):
        trinity = load_item("sheen").copy(update={"name": "Trinity Force", "limit_groups": {"3078": 1}})

        response = simulate([action("ba")], blue={"items": ["trinity", "trinity"]}, documents={"trinity": trinity})

        assert response.status_code == 400
        assert response.json()["detail"] == "By blue: Only 1 Trinity Force per build"


def damage_to_red(effect_list: list[dict]) -> float:
    return sum(result["value"] for event in effect_list for result in event["result"]
               if result["type_"] == "Damage" and result["target"] == "red")


class TestItemContribution:
    def contribution(self, simulate, combo, items, **request):
        return simulate(combo, blue={"items": items}, url="/simulation/contribution", side="blue", **request)

    def test_one_run_per_item_in_slot_order(self, simulate, loggers):
        response = self.contribution(simulate, [action("ba")], ["sheen", None, "black_cleaver"])

        assert response.status_code == 200
        assert [entry["slot"] for entry in response.json()["items"]] == ["i1", "i3"]

    def test_a_run_lacks_only_its_item(self, simulate, loggers):
        combo = [action("ba")] * 3
        whole = damage_to_red(simulate(combo, blue={"items": ["black_cleaver"]}).json()["effect_list"])
        bare = damage_to_red(simulate(combo).json()["effect_list"])

        runs = self.contribution(simulate, combo, ["black_cleaver"]).json()["items"]

        assert damage_to_red(runs[0]["effect_list"]) == pytest.approx(bare)
        assert bare < whole

    def test_the_items_active_goes_with_it(self, simulate, loggers):
        response = self.contribution(simulate, [action("i2"), action("ba")], ["sheen", "hextech_gunblade"])

        sheen, gunblade = response.json()["items"]
        assert "Hextech Gunblade" in origins_of(sheen)
        assert "Hextech Gunblade" not in origins_of(gunblade) and gunblade["error"] is None
        assert [timing["action_type"] for timing in gunblade["actions"]] == ["ba"]

    def test_the_run_without_items_lacks_all_of_them_and_their_actions(self, simulate, loggers):
        combo = [action("i2"), action("ba")]
        bare = simulate([action("ba")]).json()

        body = self.contribution(simulate, combo, ["black_cleaver", "hextech_gunblade"]).json()

        assert damage_to_red(body["without_items"]["effect_list"]) == pytest.approx(damage_to_red(bare["effect_list"]))

    def test_a_single_items_run_is_the_run_without_items(self, simulate, loggers):
        body = self.contribution(simulate, [action("ba")], ["black_cleaver"]).json()

        assert body["without_items"]["effect_list"] == body["items"][0]["effect_list"]
        assert self.contribution(simulate, [action("ba")], []).json() == {"items": [], "without_items": None}

    def test_health_left_counts_an_items_health(self, simulate, loggers):
        red = {"champion_id": "darius", "level": 6, "ability_points": {"q": 1, "w": 1, "e": 1, "r": 1},
               "items": ["black_cleaver", "sheen"]}

        body = simulate([action("ba")], red=red, url="/simulation/contribution", side="red").json()

        without_cleaver, without_sheen = (run["health_left"]["red"] for run in body["items"])
        assert without_sheen - without_cleaver == pytest.approx(400)

    def test_a_failed_run_is_answered_in_its_entry(self, simulate, loggers, monkeypatch):
        def fails_without_an_item(blue, red, **kwargs):
            if not any(blue.items):
                raise ComboError("Not enough mana")
            return Simulation(blue, red, **kwargs)
        monkeypatch.setattr(simulation, "Simulation", fails_without_an_item)

        response = self.contribution(simulate, [action("ba")], ["black_cleaver"])

        run = response.json()["items"][0]
        assert response.status_code == 200 and run["effect_list"] == []
        assert run["error"]["code"] == "invalid_combo" and "Not enough mana" in run["error"]["detail"]
        loggers["sim"].error.assert_called_once()

    def test_an_invalid_build_fails_as_a_whole(self, simulate, loggers):
        response = self.contribution(simulate, [action("ba")], ["sheen"], level=19)

        assert response.status_code == 400

    def test_the_side_is_a_champion(self, simulate, loggers):
        response = simulate([action("ba")], url="/simulation/contribution", side="blue.tibbers")

        assert response.status_code == 422


def dummy(**setup) -> dict:
    return {"dummy": {}, "level": 1, "ability_points": {"q": 0, "w": 0, "e": 0, "r": 0}} | setup


class TestTargetDummy:
    def test_its_settings_are_bonus_health_and_resistances(self, simulate, loggers):
        red = dummy(dummy={"bonus_health": 2000, "bonus_resistances": 50})

        stats = simulate([], red=red, url="/simulation/setup").json()["red"]["stats"]

        assert (stats["hp"], stats["armor"], stats["mr"]) == (3000, 50, 50)

    def test_it_carries_items(self, simulate, loggers):
        stats = simulate([], red=dummy(items=["thornmail"]), url="/simulation/setup").json()["red"]["stats"]

        assert (stats["hp"], stats["armor"]) == (1150, 75)

    def test_it_takes_damage_like_a_champion(self, simulate, loggers):
        response = simulate([action("ba")], red=dummy())

        assert response.status_code == 200
        assert response.json()["damage"] > 0

    def test_it_cant_act(self, simulate, loggers):
        body = simulate([action("ba"), {"actor": "red", "target": "blue", "action_type": "ba"}], red=dummy()).json()

        assert (body["code"], body["action_index"]) == ("invalid_combo", 1)

    @pytest.mark.parametrize("red", [
        {"champion_id": "darius", "dummy": {}, "level": 1, "ability_points": {"q": 0, "w": 0, "e": 0, "r": 0}},
        {"level": 1, "ability_points": {"q": 0, "w": 0, "e": 0, "r": 0}},
        dummy(level=6),
        dummy(runes=["conqueror"]),
        dummy(summonerspells=["flash", None]),
    ])
    def test_a_side_is_a_champion_or_a_plain_dummy(self, simulate, loggers, red):
        assert simulate([], red=red).status_code == 422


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
        assert body["detail"] == "Unexpected error"
        assert body["error_id"] in loggers["alert"].error.call_args.args[0]
        assert isinstance(loggers["alert"].error.call_args.kwargs["exc_info"], RuntimeError)

    def test_the_admin_app_shows_the_internals(self, loggers):
        app = FastAPI()
        errors.add_error_handlers(app, show_internals=True)

        @app.get("/broken")
        async def broken():
            raise RuntimeError("database fell over")

        assert send(app, "GET", "/broken").json()["detail"] == "RuntimeError: database fell over"
