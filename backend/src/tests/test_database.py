from unittest.mock import Mock

import pytest

import src.server.database as database
from src.server.database import _keys_query, _resolve_stage_images, patch_document
from src.server.models.image import Image
from src.server.models.patch import NewPatch, Patch, RuneTree


def test_patch_document_has_string_tree_ids_and_reads_back():
    tree = RuneTree(name="Domination", image=Image(full="7200_domination.1a2b3c4d.png", group="rune"))
    patch = NewPatch(patch="16.23.1", rune_trees={8100: tree})

    document = patch_document(patch)

    assert list(document["rune_trees"]) == ["8100"]
    assert Patch(_id="0123456789abcdef01234567", **document).rune_trees == {8100: tree}


def test_keys_query_counts_a_shard_per_row_and_a_tree_rune_once():
    assert _keys_query("rune", [(8112, None), (5008, 1), (5008, 2)]) == {
        "$or": [{"rune_id": {"$in": [8112]}}, {"rune_id": 5008, "row": 1}, {"rune_id": 5008, "row": 2}]}
    assert _keys_query("champion", ["Veigar"]) == {"champion_id": {"$in": ["Veigar"]}}
    assert _keys_query("summonerspell", ["SummonerFlash"]) == {"key": {"$in": ["SummonerFlash"]}}


@pytest.mark.asyncio
async def test_only_the_listed_objects_count(monkeypatch):
    queries = []

    async def count_documents(query):
        queries.append(query)
        return 1
    for name in ("champion_collection", "item_collection", "rune_collection", "summonerspell_collection"):
        monkeypatch.setattr(database, name, Mock(count_documents=count_documents))
    keys = {"champion": ["Veigar"], "item": ["1001"], "rune": [], "summonerspell": []}

    counts = await database.count_patch_documents("16.23.1", keys)

    assert counts["loaded_item_count"] == 1
    assert queries[2] == {"$and": [{"patch": "16.23.1"}, {"item_id": {"$in": ["1001"]}}]}
    assert queries[3]["$and"][0] == queries[2]  # changed: the same objects, with changes


def test_stage_images_come_from_the_champions_icons():
    second = {"full": "aatrox_q2.png", "group": "spell"}
    champion = {"icons": {"aatrox_q2": second}, "w": {}, "e": {}, "r": {},
                "q": {"stages": [{"icon": None}, {"icon": "aatrox_q2"}, {"icon": "renamed"}]}}

    _resolve_stage_images(champion)

    assert champion["q"]["stage_images"] == [None, second, None]
    assert champion["w"]["stage_images"] == []
