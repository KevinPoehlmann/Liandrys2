import asyncio
import json
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from bson.errors import InvalidId
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.server.loader.patchloader import patch_load_lock
from src.server.models.change import Change
from src.server.models.champion import Champion, RawChampion
from src.server.models.image import Image
from src.server.models.item import Item, RawItem
from src.server.models.ownership import hand_made_tag
from src.server.models.patch import Patch, RuneTree
from src.server.models.enums import Stat
from src.server.models.rule import Input, StatModifier
from src.server.models.rune import RawRune, Rune
from src.server.models.summonerspell import RawSummonerspell, Summonerspell
from src.admin import UncachedStaticFiles
from src.server.routes import champion, item, rune, summonerspell
from src.server.routes import patch as patch_routes
from src.tests.test_champion_builder import cougar_reading_takedown, raw_champion


# One entry per type: route module, prefix, fixture, model, the fetch and update function names in the module.
CASES = [
    (champion, "champion", "test_group/champions/riven.json", Champion, "fetch_champion_by_id", "update_champion"),
    (item, "item", "test_group/items/sheen.json", Item, "fetch_item_by_id", "update_item"),
    (rune, "rune", "test_group/runes/conqueror.json", Rune, "fetch_rune_by_id", "update_rune"),
    (summonerspell, "summonerspell", "test_group/summonerspells/ignite.json", Summonerspell,
     "fetch_summonerspell_by_id", "update_summonerspell"),
]


VERSION_FETCHES = {champion: "fetch_champion_versions", item: "fetch_item_versions", rune: "fetch_rune_versions",
                   summonerspell: "fetch_summonerspell_versions"}


@pytest.fixture(autouse=True)
def no_other_patches(monkeypatch) -> dict:
    """The PUT copies forward into later patches; here there are none unless a test sets them."""
    fetches = {module: AsyncMock(return_value=[]) for module in VERSION_FETCHES}
    for module, fetch in VERSION_FETCHES.items():
        monkeypatch.setattr(module, fetch, fetches[module])
    monkeypatch.setattr("src.server.routes.patch_history.fetch_live_patch_names", AsyncMock(return_value=[]))
    monkeypatch.setattr("src.server.routes.helpers.count_outdated_documents", AsyncMock(return_value={"item": 0}))
    return fetches


def load(path: str) -> dict:
    with open(f"src/tests/static/{path}", encoding="utf-8") as file:
        return json.load(file)


def request(module, prefix: str, method: str, url: str, **kwargs):
    # Starlette's TestClient doesn't work with this httpx version, so the ASGI transport is used directly.
    app = FastAPI()
    app.include_router(module.router, prefix=f"/{prefix}")
    app.include_router(module.admin, prefix=f"/admin/{prefix}")

    async def send():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, url, **kwargs)
    return asyncio.run(send())


@pytest.mark.parametrize("module, prefix, path, model, fetch, _", CASES)
def test_get_returns_the_document_with_id(monkeypatch, module, prefix, path, model, fetch, _):
    document = model.parse_obj(load(path))
    monkeypatch.setattr("src.server.routes.helpers." + fetch, AsyncMock(return_value=document))

    response = request(module, prefix, "GET", f"/{prefix}/{document.id}")

    assert response.status_code == 200
    assert model.parse_obj(response.json()) == document
    assert response.json()["_id"] == document.id


def patch_lookup(monkeypatch, preview: bool) -> None:
    patch = Patch(_id="0123456789abcdef01234567", patch="16.23.1", preview=preview)
    monkeypatch.setattr("src.server.routes.helpers.fetch_patch_by_name", AsyncMock(return_value=patch))


def stored_lookup(monkeypatch, fetch: str, document) -> None:
    monkeypatch.setattr("src.server.routes.helpers." + fetch, AsyncMock(return_value=document))


def json_headers(loaded) -> dict:
    return {"Content-Type": "application/json", "If-Match": hand_made_tag(loaded)}


def saving(monkeypatch, module, update: str, modified_count: int = 1) -> AsyncMock:
    saved = AsyncMock(return_value=SimpleNamespace(matched_count=1, modified_count=modified_count))
    monkeypatch.setattr(f"{module.__name__}.{update}", saved)
    return saved


@pytest.mark.parametrize("module, prefix, path, model, fetch, update", CASES)
def test_put_parses_the_body_and_saves_it(monkeypatch, module, prefix, path, model, fetch, update):
    body = load(path)
    saved = saving(monkeypatch, module, update)
    stored_lookup(monkeypatch, fetch, model.parse_obj(body))
    patch_lookup(monkeypatch, preview=False)

    response = request(module, prefix, "PUT", f"/admin/{prefix}/", json=body,
                       headers={"If-Match": hand_made_tag(model.parse_obj(body))})

    assert response.status_code == 200
    assert saved.await_args.args[0] == model.parse_obj(body)


@pytest.mark.parametrize("module, prefix, path, model, fetch, update", CASES)
def test_put_on_a_pbe_preview_is_rejected(monkeypatch, module, prefix, path, model, fetch, update):
    saved = AsyncMock()
    monkeypatch.setattr(f"{module.__name__}.{update}", saved)
    stored_lookup(monkeypatch, fetch, model.parse_obj(load(path)))
    patch_lookup(monkeypatch, preview=True)

    response = request(module, prefix, "PUT", f"/admin/{prefix}/", json=load(path))

    assert response.status_code == 409
    saved.assert_not_called()


@pytest.mark.parametrize("module, prefix, path, model, _, update", CASES)
def test_put_rejects_an_invalid_body(monkeypatch, module, prefix, path, model, _, update):
    monkeypatch.setattr(f"{module.__name__}.{update}", AsyncMock())

    response = request(module, prefix, "PUT", f"/admin/{prefix}/", json={"name": "only a name"})

    assert response.status_code == 422


# The types whose PUT already takes only the hand-made part; the others follow. Per type: where a hand-made
# container is, and who holds the loader's values (an item's effects share the item's).
PARTS = {champion: (lambda doc: doc.q, lambda doc: doc.q),
         summonerspell: (lambda doc: doc.ability, lambda doc: doc.ability),
         rune: (lambda doc: doc.passive, lambda doc: doc.passive),
         item: (lambda doc: doc.passives[0], lambda doc: doc)}
HAND_MADE_CASES = [(*case, *PARTS[case[0]]) for case in CASES if case[0] in PARTS]


def edited(document, container, values_owner):
    """The editor's copy of the stored document: a hand-made change, plus loader fields that went stale meanwhile."""
    body = document.copy(deep=True)
    container(body).assumptions = ["edited by hand"]
    values_owner(body).values = {"BaseDamage": "999"}
    body.patch = "16.24.1"
    body.validated = True
    return body


@pytest.mark.parametrize("module, prefix, path, model, fetch, update, container, values_owner", HAND_MADE_CASES)
class TestHandMadePut():

    def put(self, module, prefix, body, loaded=None, tag=None):
        """`loaded`: the document the editor loaded, `body` if not given."""
        return request(module, prefix, "PUT", f"/admin/{prefix}/", content=body.json(by_alias=True),
                       headers=json_headers(loaded or body) if tag is None else {"If-Match": tag})

    def test_only_the_hand_made_part_is_saved(self, monkeypatch, module, prefix, path, model, fetch, update,
                                              container, values_owner):
        stored = model.parse_obj(load(path))
        saved = saving(monkeypatch, module, update)
        stored_lookup(monkeypatch, fetch, stored)
        patch_lookup(monkeypatch, preview=False)

        response = self.put(module, prefix, edited(stored, container, values_owner), stored)

        written = saved.await_args.args[0]
        assert container(written).assumptions == ["edited by hand"]
        assert values_owner(written).values == values_owner(stored).values
        assert written.patch == stored.patch
        assert model.parse_obj(response.json()["document"]) == written
        assert response.json()["warnings"] == []

    def test_validated_is_computed_from_the_container(self, monkeypatch, module, prefix, path, model, fetch, update,
                                                      container, values_owner):
        stored = model.parse_obj(load(path))
        body = edited(stored, container, values_owner)
        container(body).validated = False
        saved = saving(monkeypatch, module, update)
        stored_lookup(monkeypatch, fetch, stored)
        patch_lookup(monkeypatch, preview=False)

        self.put(module, prefix, body, stored)

        assert not saved.await_args.args[0].validated

    def test_the_stored_patch_decides_about_the_preview(self, monkeypatch, module, prefix, path, model, fetch, update,
                                                        container, values_owner):
        stored = model.parse_obj(load(path))
        saved = saving(monkeypatch, module, update)
        stored_lookup(monkeypatch, fetch, stored)
        def only_the_stored_patch_is_a_preview(name):
            return Patch(_id="0123456789abcdef01234567", patch=name, preview=name == stored.patch)
        monkeypatch.setattr("src.server.routes.helpers.fetch_patch_by_name",
                            AsyncMock(side_effect=only_the_stored_patch_is_a_preview))

        response = self.put(module, prefix, edited(stored, container, values_owner), stored)

        assert response.status_code == 409
        saved.assert_not_called()

    def test_saving_without_changes_is_fine(self, monkeypatch, module, prefix, path, model, fetch, update,
                                            container, values_owner):
        stored = model.parse_obj(load(path))
        saving(monkeypatch, module, update, modified_count=0)
        stored_lookup(monkeypatch, fetch, stored)
        patch_lookup(monkeypatch, preview=False)

        assert self.put(module, prefix, stored).status_code == 200

    def test_saving_during_a_patch_load_is_rejected(self, monkeypatch, module, prefix, path, model, fetch, update,
                                                    container, values_owner):
        stored = model.parse_obj(load(path))
        saved = saving(monkeypatch, module, update)
        stored_lookup(monkeypatch, fetch, stored)
        patch_lookup(monkeypatch, preview=False)
        monkeypatch.setattr("src.server.routes.helpers.patch_load_lock", SimpleNamespace(locked=lambda: True))

        assert self.put(module, prefix, stored).status_code == 409
        saved.assert_not_called()

    def test_an_input_hiding_a_formula_variable_is_rejected(self, monkeypatch, module, prefix, path, model, fetch,
                                                            update, container, values_owner):
        stored = model.parse_obj(load(path))
        body = stored.copy(deep=True)
        container(body).inputs = [Input(name="pyromania_start"), Input(name="bonus_ad")]
        saved = saving(monkeypatch, module, update)
        stored_lookup(monkeypatch, fetch, stored)
        patch_lookup(monkeypatch, preview=False)

        response = self.put(module, prefix, body, stored)

        assert response.status_code == 422
        assert "bonus_ad" in response.json()["detail"] and "pyromania_start" not in response.json()["detail"]
        saved.assert_not_called()

    def test_a_change_the_simulation_cant_run_is_rejected(self, monkeypatch, module, prefix, path, model, fetch, update,
                                                          container, values_owner):
        stored = model.parse_obj(load(path))
        body = stored.copy(deep=True)
        container(body).stats = [StatModifier(stat=Stat.AD, formula="NoSuchValue")]
        saved = saving(monkeypatch, module, update)
        stored_lookup(monkeypatch, fetch, stored)
        patch_lookup(monkeypatch, preview=False)

        response = self.put(module, prefix, body, stored)

        assert response.status_code == 422
        assert "NoSuchValue" in response.json()["detail"]
        saved.assert_not_called()

    def test_a_failure_the_stored_document_had_already_is_only_a_warning(self, monkeypatch, module, prefix, path, model,
                                                                         fetch, update, container, values_owner):
        stored = model.parse_obj(load(path))
        container(stored).stats = [StatModifier(stat=Stat.AD, formula="NoSuchValue")]
        body = edited(stored, container, values_owner)
        saving(monkeypatch, module, update)
        stored_lookup(monkeypatch, fetch, stored)
        patch_lookup(monkeypatch, preview=False)

        response = self.put(module, prefix, body, stored)

        assert response.status_code == 200
        assert "NoSuchValue" in response.json()["warnings"][0]

    def test_an_unknown_id_is_a_404(self, monkeypatch, module, prefix, path, model, fetch, update,
                                    container, values_owner):
        saved = saving(monkeypatch, module, update)
        stored_lookup(monkeypatch, fetch, None)

        assert self.put(module, prefix, model.parse_obj(load(path))).status_code == 404
        saved.assert_not_called()

    def test_the_get_answers_the_tag_the_put_needs(self, monkeypatch, module, prefix, path, model, fetch, update,
                                                   container, values_owner):
        stored = model.parse_obj(load(path))
        saving(monkeypatch, module, update)
        stored_lookup(monkeypatch, fetch, stored)
        patch_lookup(monkeypatch, preview=False)

        loaded = request(module, prefix, "GET", f"/{prefix}/{stored.id}")
        body = edited(stored, container, values_owner)
        response = self.put(module, prefix, body, tag=loaded.headers["ETag"])

        assert response.status_code == 200
        assert response.headers["ETag"] == hand_made_tag(model.parse_obj(response.json()["document"]))

    @pytest.mark.parametrize("tag, status", [(None, 428), ('"loaded-before-a-later-save"', 412)])
    def test_a_save_without_the_current_tag_is_rejected(self, monkeypatch, module, prefix, path, model, fetch, update,
                                                        container, values_owner, tag, status):
        stored = model.parse_obj(load(path))
        saved = saving(monkeypatch, module, update)
        stored_lookup(monkeypatch, fetch, stored)
        patch_lookup(monkeypatch, preview=False)

        response = request(module, prefix, "PUT", f"/admin/{prefix}/",
                           content=edited(stored, container, values_owner).json(by_alias=True),
                           headers={"Content-Type": "application/json"} | ({"If-Match": tag} if tag else {}))

        assert response.status_code == status
        saved.assert_not_called()


def send_champion(monkeypatch, stored: Champion, body: Champion, raw: RawChampion | None = None):
    saved = saving(monkeypatch, champion, "update_champion")
    stored_lookup(monkeypatch, "fetch_champion_by_id", stored)
    patch_lookup(monkeypatch, preview=False)
    monkeypatch.setattr(champion, "fetch_raw_champion", AsyncMock(return_value=raw or raw_champion("Nidalee")))
    response = request(champion, "champion", "PUT", "/admin/champion/", content=body.json(by_alias=True),
                       headers=json_headers(stored))
    return response, saved


def put_champion(monkeypatch, stored: Champion, body: Champion, raw: RawChampion | None = None) -> Champion:
    response, saved = send_champion(monkeypatch, stored, body, raw)
    assert response.status_code == 200
    return saved.await_args.args[0]


class TestChampionPut():

    def test_the_loaders_part_of_an_ability_stays_stored(self, monkeypatch):
        stored = Champion.parse_obj(load("test_group/champions/riven.json"))
        body = stored.copy(deep=True)
        body.q.maxrank, body.q.image.full, body.hp, body.adaptive_type = 9, "stale.png", 1.0, "magic"
        body.q.assumptions = ["edited"]

        written = put_champion(monkeypatch, stored, body)

        assert (written.q.maxrank, written.q.image, written.hp) == (stored.q.maxrank, stored.q.image, stored.hp)
        assert written.adaptive_type == stored.adaptive_type
        assert written.q.assumptions == ["edited"]

    def test_a_known_extra_ability_is_merged(self, monkeypatch):
        stored = Champion.parse_obj(load("test_group/champions/nidalee.json"))
        stored.extra_abilities[0].changes = [Change(source="data", text="hotfix")]
        body = Champion.parse_obj(load("test_group/champions/nidalee.json"))
        body.extra_abilities[0].values, body.extra_abilities[0].assumptions = {"BaseDamage": "999"}, ["edited"]

        written = put_champion(monkeypatch, stored, body)

        assert written.extra_abilities[0].values == stored.extra_abilities[0].values
        assert written.extra_abilities[0].changes == [Change(source="data", text="hotfix")]
        assert written.extra_abilities[0].assumptions == ["edited"]

    def test_a_new_extra_ability_comes_without_the_loaders_data(self, monkeypatch):
        stored = Champion.parse_obj(load("test_group/champions/nidalee.json"))
        body = stored.copy(deep=True)
        # A draft without stages: the simulation can't run it yet, its formulas would miss the loader's values.
        new = body.extra_abilities[0].copy(update={"key": "new", "name": "New", "tooltip": "made up", "stages": [],
                                                   "buffs": [], "assumptions": ["drafted"], "spell": None})
        body.extra_abilities = [*body.extra_abilities, new]

        written = put_champion(monkeypatch, stored, body)

        assert [extra.key for extra in written.extra_abilities] == ["takedown", "pounce", "swipe", "new"]
        assert (written.extra_abilities[-1].values, written.extra_abilities[-1].tooltip) == ({}, "")
        assert (written.extra_abilities[-1].name, written.extra_abilities[-1].assumptions) == ("New", ["drafted"])

    def test_a_picked_spell_brings_its_data_with_the_save(self, monkeypatch):
        stored = Champion.parse_obj(load("test_group/champions/nidalee.json"))
        body = stored.copy(deep=True)
        new = body.extra_abilities[0].copy(update={"key": "new", "name": "Typed", "stages": [], "buffs": [],
                                                   "spell": "Takedown"})
        body.extra_abilities = [*body.extra_abilities, new]

        written = put_champion(monkeypatch, stored, body)

        assert written.extra_abilities[-1].name == "Takedown / Javelin Toss"
        assert written.extra_abilities[-1].values == stored.extra_abilities[0].values
        assert "TotalTakedownDamage" in written.extra_abilities[-1].tooltip


    def test_values_reading_an_extra_abilitys_spell_resolve_with_the_save(self, monkeypatch):
        stored = Champion.parse_obj(load("test_group/champions/nidalee.json"))
        body = stored.copy(deep=True)
        body.r.values = {**body.r.values, "BaseDamage": "999"}

        written = put_champion(monkeypatch, stored, body, cougar_reading_takedown())

        assert written.r.values["ReadsTakedown"] == "x1.BuffDuration"
        assert written.r.values == stored.r.values | {"ReadsTakedown": "x1.BuffDuration"}


    def test_a_spell_the_raw_data_lacks_is_rejected(self, monkeypatch):
        stored = Champion.parse_obj(load("test_group/champions/nidalee.json"))
        body = stored.copy(deep=True)
        body.extra_abilities[1].spell = "NoSuchSpell"

        response, saved = send_champion(monkeypatch, stored, body)

        assert response.status_code == 422
        assert "NoSuchSpell" in response.json()["detail"]
        saved.assert_not_called()


    def test_removing_an_extra_ability_a_buff_puts_on_a_key_is_rejected(self, monkeypatch):
        stored = Champion.parse_obj(load("test_group/champions/nidalee.json"))
        body = stored.copy(deep=True)
        body.extra_abilities = body.extra_abilities[1:]

        response, saved = send_champion(monkeypatch, stored, body)

        assert response.status_code == 422
        assert "'takedown'" in response.json()["detail"]
        saved.assert_not_called()

    def test_an_unvalidated_extra_ability_unvalidates_the_champion(self, monkeypatch):
        stored = Champion.parse_obj(load("test_group/champions/nidalee.json"))
        body = stored.copy(deep=True)
        body.extra_abilities[1].validated = False

        assert not put_champion(monkeypatch, stored, body).validated

    @pytest.mark.parametrize("key", ["pounce", "q"])
    def test_an_extra_ability_key_is_unique_and_no_slot_name(self, monkeypatch, key):
        stored = Champion.parse_obj(load("test_group/champions/nidalee.json"))
        body = stored.copy(deep=True)
        body.extra_abilities[0].key = key

        response, saved = send_champion(monkeypatch, stored, body)

        assert response.status_code == 422 and key in response.json()["detail"]
        saved.assert_not_called()


class TestSaveSafety():

    def test_no_save_while_documents_wait_for_a_migration(self, monkeypatch):
        # Saving would store today's defaults, and the migration would skip them as already set.
        monkeypatch.setattr("src.server.routes.helpers.count_outdated_documents",
                            AsyncMock(return_value={"champion": 3, "item": 0}))
        stored = Champion.parse_obj(load("test_group/champions/riven.json"))

        response, saved = send_champion(monkeypatch, stored, stored)

        assert response.status_code == 409 and "3 champion" in response.json()["detail"]
        saved.assert_not_called()

    def test_of_two_saves_with_the_same_tag_only_the_first_wins(self, monkeypatch):
        stored = Champion.parse_obj(load("test_group/champions/riven.json"))
        database = {"current": stored}

        async def fetch(_):
            await asyncio.sleep(0)  # lets the other request run, as a real DB read does
            return database["current"]

        async def update(document):
            assert patch_load_lock.locked()  # no load or migration can start meanwhile
            await asyncio.sleep(0)
            database["current"] = document
            return SimpleNamespace(matched_count=1)
        monkeypatch.setattr("src.server.routes.helpers.fetch_champion_by_id", fetch)
        monkeypatch.setattr(champion, "update_champion", update)
        patch_lookup(monkeypatch, preview=False)
        first, second = stored.copy(deep=True), stored.copy(deep=True)
        first.q.assumptions, second.q.assumptions = ["first"], ["second"]

        async def both():
            app = FastAPI()
            app.include_router(champion.admin, prefix="/admin/champion")
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                return await asyncio.gather(*(client.put("/admin/champion/", content=body.json(by_alias=True),
                                                         headers=json_headers(stored)) for body in (first, second)))
        responses = asyncio.run(both())

        assert [response.status_code for response in responses] == [200, 412]
        assert database["current"].q.assumptions == ["first"]

    def test_the_puts_tag_is_the_one_a_later_get_answers(self, monkeypatch):
        stored = Champion.parse_obj(load("test_group/champions/riven.json"))
        body = json.loads(stored.json(by_alias=True))
        body["q"]["inputs"].append({"name": "chosen_stacks"})  # no default: Pydantic 1 keeps the int 0, a read 0.0
        saved = saving(monkeypatch, champion, "update_champion")
        stored_lookup(monkeypatch, "fetch_champion_by_id", stored)
        patch_lookup(monkeypatch, preview=False)

        response = request(champion, "champion", "PUT", "/admin/champion/", json=body, headers=json_headers(stored))

        read_back = Champion.parse_obj(saved.await_args.args[0].dict(by_alias=True))
        assert response.headers["ETag"] == hand_made_tag(read_back)

    @pytest.mark.parametrize("module, prefix, path, model, fetch, _", CASES)
    def test_an_invalid_id_is_a_404(self, monkeypatch, module, prefix, path, model, fetch, _):
        stored_lookup(monkeypatch, fetch, None)
        monkeypatch.setattr("src.server.routes.helpers." + fetch, AsyncMock(side_effect=InvalidId("not an id")))

        assert request(module, prefix, "GET", f"/{prefix}/no-id").status_code == 404


def test_only_a_stat_shard_finds_its_versions_by_row(no_other_patches):
    tree_rune = Rune.parse_obj(load("test_group/runes/conqueror.json"))
    shard = Rune.parse_obj(load("test_group/runes/adaptive_force_flex.json"))

    asyncio.run(rune.rune_versions(tree_rune))
    asyncio.run(rune.rune_versions(shard))

    assert [call.args for call in no_other_patches[rune].await_args_list] == [(tree_rune.rune_id, None),
                                                                              (shard.rune_id, shard.row)]


def test_a_passive_can_be_removed_by_hand(monkeypatch):
    stored = Item.parse_obj(load("test_group/items/sheen.json"))
    body = stored.copy(deep=True)
    body.passives = []
    saved = saving(monkeypatch, item, "update_item")
    stored_lookup(monkeypatch, "fetch_item_by_id", stored)
    patch_lookup(monkeypatch, preview=False)

    request(item, "item", "PUT", "/admin/item/", content=body.json(by_alias=True), headers=json_headers(stored))

    written = saved.await_args.args[0]
    assert written.passives == [] and written.validated  # only stats left, nothing to enter by hand


def test_a_stat_shard_is_read_only(monkeypatch):
    shard = Rune.parse_obj(load("test_group/runes/adaptive_force_flex.json"))
    saved = saving(monkeypatch, rune, "update_rune")
    stored_lookup(monkeypatch, "fetch_rune_by_id", shard)
    patch_lookup(monkeypatch, preview=False)

    response = request(rune, "rune", "PUT", "/admin/rune/", content=shard.json(by_alias=True),
                       headers={"Content-Type": "application/json"})

    assert response.status_code == 409
    saved.assert_not_called()


class TestRuneTrees():

    def test_the_patchs_own_trees(self, monkeypatch):
        tree = RuneTree(name="Domination", image=Image(full="7200_domination.1a2b3c4d.png", group="rune"))
        patch = Patch(_id="0123456789abcdef01234567", patch="16.23.1", rune_trees={8100: tree})
        monkeypatch.setattr(rune, "fetch_patch_by_name", AsyncMock(return_value=patch))

        response = request(rune, "rune", "GET", "/rune/trees/16.23.1")

        assert response.json() == {"8100": tree.dict()}


    def test_an_unknown_patch_is_a_404(self, monkeypatch):
        monkeypatch.setattr(rune, "fetch_patch_by_name", AsyncMock(return_value=None))

        assert request(rune, "rune", "GET", "/rune/trees/1.1.1").status_code == 404


RAW_FETCHES = {champion: "fetch_raw_champion", item: "fetch_raw_item", rune: "fetch_raw_rune",
               summonerspell: "fetch_raw_summonerspell"}
FETCHED = {"patch": "16.23.1", "build": "16.23.1", "fetched_at": datetime(2026, 11, 29)}


def later_patches(monkeypatch, no_other_patches: dict, stored: Champion) -> Champion:
    later = stored.copy(update={"patch": "16.24.1", "id": "0123456789abcdef01234568"}, deep=True)
    later.q.validated = False
    no_other_patches[champion].return_value = [later, stored]  # unordered, as from the DB
    monkeypatch.setattr("src.server.routes.patch_history.fetch_live_patch_names",
                        AsyncMock(return_value=["16.23.1", "16.24.1"]))
    return later


def test_the_put_copies_forward_and_answers_where(monkeypatch, no_other_patches):
    stored = Champion.parse_obj(load("test_group/champions/riven.json"))
    later_patches(monkeypatch, no_other_patches, stored)
    body = stored.copy(deep=True)
    body.q.assumptions = ["edited"]

    response, saved = send_champion(monkeypatch, stored, body)

    assert response.json()["copied"] == [f"16.24.1: {stored.q.name}"]
    assert [call.args[0].patch for call in saved.await_args_list] == ["16.23.1", "16.24.1"]


def test_the_history_of_a_champion(monkeypatch, no_other_patches):
    stored = Champion.parse_obj(load("test_group/champions/riven.json"))  # 16.23.1, Q validated
    later = later_patches(monkeypatch, no_other_patches, stored)
    latest = later.copy(update={"patch": "16.25.1"}, deep=True)
    later.q.changes = [Change(source="data", text="BaseDamage: 10 ⇒ 20")]
    no_other_patches[champion].return_value = [stored, later, latest]
    monkeypatch.setattr("src.server.routes.patch_history.fetch_live_patch_names",
                        AsyncMock(return_value=["16.23.1", "16.24.1", "16.25.1"]))
    stored_lookup(monkeypatch, "fetch_champion_by_id", latest)

    response = request(champion, "champion", "GET", f"/admin/champion/{latest.id}/history")

    [history] = response.json()
    assert history["slot"] == "q"
    assert [(entry["patch"], len(entry["changes"])) for entry in history["patches"]] == [("16.24.1", 1),
                                                                                         ("16.25.1", 0)]


@pytest.mark.parametrize("module, prefix, path, model, fetch, _", CASES)
def test_the_editor_schema_is_the_documents(module, prefix, path, model, fetch, _):
    response = request(module, prefix, "GET", f"/admin/{prefix}/schema")

    assert response.status_code == 200
    assert response.json()["title"] == model.__name__


def test_the_raw_data_is_split_by_slot(monkeypatch):
    document = Champion.parse_obj(load("test_group/champions/riven.json"))
    stored_lookup(monkeypatch, "fetch_champion_by_id", document)
    monkeypatch.setattr(champion, "fetch_raw_champion", AsyncMock(return_value=raw_champion("Veigar", wiki=True)))

    sources = request(champion, "champion", "GET", f"/admin/champion/{document.id}/raw").json()

    assert set(sources) == {"passive", "q", "w", "e", "r"}
    assert sources["q"]["record"]["mScriptName"] == "VeigarBalefulStrike"
    assert [template["title"] for template in sources["q"]["wiki"]] == ["Template:Data Veigar/Baleful Strike"]
    assert [text["label"] for text in sources["q"]["texts"]][:2] == ["Description", "Leveling"]


def test_extra_abilities_have_their_spells_raw_data(monkeypatch):
    document = Champion.parse_obj(load("test_group/champions/nidalee.json"))
    stored_lookup(monkeypatch, "fetch_champion_by_id", document)
    monkeypatch.setattr(champion, "fetch_raw_champion", AsyncMock(return_value=raw_champion("Nidalee")))

    sources = request(champion, "champion", "GET", f"/admin/champion/{document.id}/raw").json()

    keys = ("takedown", "pounce", "swipe")
    assert [sources[key]["record"]["mScriptName"] for key in keys] == ["Takedown", "Pounce", "Swipe"]


def test_the_spells_an_extra_ability_can_take(monkeypatch):
    document = Champion.parse_obj(load("test_group/champions/nidalee.json"))
    stored_lookup(monkeypatch, "fetch_champion_by_id", document)
    monkeypatch.setattr(champion, "fetch_raw_champion", AsyncMock(return_value=raw_champion("Nidalee")))

    choices = request(champion, "champion", "GET", f"/admin/champion/{document.id}/spells").json()

    assert {"spell": "Takedown", "name": "Takedown / Javelin Toss", "icon": "nidalee_q2"} in choices


OTHER_RAWS = [
    (RawItem(item_id="3057", cdragon={"itemID": 3057}, active={"mScriptName": "x"}, item_data={"name": "Sheen"},
             **FETCHED), {"item", "active"}),
    (RawRune(rune_id=8010, cdragon={"mName": "x"}, **FETCHED), {"passive"}),
    (RawSummonerspell(key="SummonerDot", cdragon={"mScriptName": "x"}, **FETCHED), {"ability"}),
]


@pytest.mark.parametrize("case, raw, slots", [(case, *raw) for case, raw in zip(CASES[1:], OTHER_RAWS)])
def test_the_raw_data_of_the_other_types(monkeypatch, case, raw, slots):
    module, prefix, path, model, fetch, _ = case
    document = model.parse_obj(load(path))
    stored_lookup(monkeypatch, fetch, document)
    monkeypatch.setattr(module, RAW_FETCHES[module], AsyncMock(return_value=raw))

    sources = request(module, prefix, "GET", f"/admin/{prefix}/{document.id}/raw").json()

    assert set(sources) == slots
    assert all(source["record"] for source in sources.values())


@pytest.mark.parametrize("module, prefix, path, model, fetch, _", CASES)
def test_missing_raw_data_is_a_404(monkeypatch, module, prefix, path, model, fetch, _):
    document = model.parse_obj(load(path))
    stored_lookup(monkeypatch, fetch, document)
    monkeypatch.setattr(module, RAW_FETCHES[module], AsyncMock(return_value=None))

    response = request(module, prefix, "GET", f"/admin/{prefix}/{document.id}/raw")

    assert response.status_code == 404
    assert document.patch in response.json()["detail"]


def get_status(monkeypatch, patches: list[str], preview: str | None):
    monkeypatch.setattr(patch_routes, "check_updates", AsyncMock(return_value=(patches, None)))
    monkeypatch.setattr(patch_routes, "check_preview", AsyncMock(return_value=preview))
    app = FastAPI()
    app.include_router(patch_routes.admin, prefix="/admin/patch")

    async def send():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await client.get("/admin/patch/status")
    return asyncio.run(send()).json()


def test_the_status_reports_a_pending_preview(monkeypatch):
    status = get_status(monkeypatch, [], "16.24.1")

    assert status["preview"] == "16.24.1"
    assert status["msg"] == "Updates available!"


def test_the_status_skips_the_preview_check_while_a_live_patch_waits(monkeypatch):
    status = get_status(monkeypatch, ["16.24.1"], "16.25.1")

    assert status["preview"] is None
    patch_routes.check_preview.assert_not_called()


def test_logs_are_never_cached(tmp_path):
    (tmp_path / "load_current.log").write_text("line", encoding="utf-8")
    app = FastAPI()
    app.mount("/logs", UncachedStaticFiles(directory=tmp_path), name="logs")

    async def send():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await client.get("/logs/load_current.log")
    response = asyncio.run(send())

    assert response.text == "line"
    assert response.headers["cache-control"] == "no-store"
