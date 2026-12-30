from unittest.mock import AsyncMock, Mock

import pytest
from bson import ObjectId

import src.server.database as db
import src.server.migrations as migrations
from src.server.loader.champion_builder import loaded_spells
from src.server.migrations import MIGRATIONS, Migration, SkippedDocument, loader_defaults, migrate
from src.tests.test_champion_builder import VEIGAR_RANKS, raw_champion


def test_every_migration_raises_the_written_version():
    assert {kind: len(steps) for kind, steps in MIGRATIONS.items()} == db.SCHEMA_VERSIONS


class TestLoaderDefaults():

    def veigar(self) -> dict:
        abilities = {slot: {"maxrank": rank, "cast_time": "0", "cost_resource": "none", "stages": [], "validated": False}
                     for slot, rank in VEIGAR_RANKS.items()}
        abilities["q"]["stages"] = [{"name": "cast"}]
        abilities["w"]["validated"] = True
        return {"champion_id": "Veigar", "patch": "16.23.1", "resource_type": "Mana", **abilities}

    def test_only_abilities_not_entered_yet_get_them(self):
        raw = raw_champion("Veigar", wiki=True)
        spells = loaded_spells(raw, VEIGAR_RANKS)

        changes = loader_defaults(self.veigar(), raw)

        assert changes == {"e.cast_time": spells["e"].cast_time, "e.cost_resource": "mana",
                           "r.cast_time": spells["r"].cast_time, "r.cost_resource": "mana"}


    async def test_the_cast_time_step_changes_nothing_else(self, monkeypatch):
        raw = raw_champion("Veigar", wiki=True)
        monkeypatch.setattr(db, "fetch_raw_champion", AsyncMock(return_value=raw))
        spells = loaded_spells(raw, VEIGAR_RANKS)

        changes = await MIGRATIONS["champion"][2].per_document(self.veigar() | {"name": "Veigar"})

        assert changes == {"e.cast_time": spells["e"].cast_time, "r.cast_time": spells["r"].cast_time}


async def test_missiles_come_from_the_raw_data(monkeypatch):
    monkeypatch.setattr(db, "fetch_raw_champion", AsyncMock(return_value=raw_champion("Veigar")))

    changes = await MIGRATIONS["champion"][1].per_document({"champion_id": "Veigar", "patch": "16.23.1", "name": "Veigar"})

    assert set(changes["missiles"]) == {"VeigarBalefulStrikeMis", "VeigarR"}
    assert changes["missiles"]["VeigarR"]["max_speed"] == 4000


async def test_gameplay_radius_comes_from_the_raw_data(monkeypatch):
    monkeypatch.setattr(db, "fetch_raw_champion", AsyncMock(return_value=raw_champion("Veigar")))

    changes = await MIGRATIONS["champion"][5].per_document({"champion_id": "Veigar", "patch": "16.23.1", "name": "Veigar"})

    assert changes == {"gameplay_radius": 55}


async def test_rank_levels_come_from_the_raw_data(monkeypatch):
    monkeypatch.setattr(db, "fetch_raw_champion", AsyncMock(return_value=raw_champion("Nidalee")))
    document = {"champion_id": "Nidalee", "patch": "16.23.1", "name": "Nidalee"}
    document |= {slot: {"maxrank": rank} for slot, rank in {"q": 5, "w": 5, "e": 5, "r": 4}.items()}

    changes = await MIGRATIONS["champion"][6].per_document(document)

    assert changes["q.rank_levels"] == [1, 3, 5, 7, 9] and changes["r.rank_levels"] == [1, 6, 11, 16]


async def test_positions_and_classes_come_from_the_raw_data(monkeypatch):
    raw = raw_champion("Veigar")
    raw.champion_data = {"client_positions": ["Middle"]}
    monkeypatch.setattr(db, "fetch_raw_champion", AsyncMock(return_value=raw))

    changes = await MIGRATIONS["champion"][8].per_document({"champion_id": "Veigar", "patch": "16.23.1", "name": "Veigar"})

    assert changes == {"positions": ["mid"], "classes": ["Mage"]}


class TestItemRequirementsAndGroups():

    async def test_they_come_from_the_raw_data(self, monkeypatch):
        raw = Mock(cdragon={"mRequiredSpellName": "SummonerSmite"}, item_data={"req": "Needs Smite."},
                   groups={"Items/ItemGroups/Boots": {"mItemGroupID": "Boots", "mMaxGroupOwnable": 1}})
        monkeypatch.setattr(db, "fetch_raw_item", AsyncMock(return_value=raw))
        document = {"item_id": "3901", "patch": "16.23.1", "name": "<rarityLegendary>Fire at Will</rarityLegendary>",
                    "requirements": "Needs Smite."}

        changes = await MIGRATIONS["item"][4].per_document(document)

        assert changes["requirements"]["summoner_spell"] == "SummonerSmite"
        assert changes["requirements"]["text"] == "Needs Smite."
        assert (changes["limit_groups"], changes["name"]) == ({"Boots": 1}, "Fire at Will")

    async def test_without_raw_data_the_text_still_moves_into_the_structure(self, monkeypatch):
        monkeypatch.setattr(db, "fetch_raw_item", AsyncMock(return_value=None))
        document = {"item_id": "3157", "patch": "16.23.1", "name": "Zhonya's", "requirements": "Old text"}

        changes = await MIGRATIONS["item"][4].per_document(document)

        assert changes == {"requirements": {"text": "Old text"}, "limit_groups": {}}


async def test_shop_classes_come_from_the_raw_data(monkeypatch):
    monkeypatch.setattr(db, "fetch_raw_item", AsyncMock(return_value=Mock(cdragon={"mItemAttributes": [16, 2, 64]})))

    changes = await MIGRATIONS["item"][7].per_document({"item_id": "3036", "patch": "16.24.1", "name": "Item"})

    assert changes == {"shop_classes": ["Mage", "Marksman"]}  # an unknown tab is left out


class TestItemPet():

    async def test_a_jungle_reward_gets_its_pet_from_the_raw_record(self, monkeypatch):
        record = {"mItemDataClient": {"inventoryIcon": "assets/items/icons2d/1101_buff.dds"}}
        monkeypatch.setattr(db, "fetch_raw_item", AsyncMock(return_value=Mock(cdragon=record)))

        changes = await MIGRATIONS["item"][5].per_document({"item_id": "1211", "patch": "16.24.1", "role": "jungle"})

        assert changes == {"pet": "1101"}

    async def test_other_items_and_missing_raw_data_get_none(self, monkeypatch):
        monkeypatch.setattr(db, "fetch_raw_item", AsyncMock(return_value=None))

        assert await MIGRATIONS["item"][5].per_document({"item_id": "1211", "patch": "16.24.1", "role": "jungle"}) == {"pet": None}
        assert await MIGRATIONS["item"][5].per_document({"item_id": "3157", "patch": "16.24.1", "role": None}) == {"pet": None}


class TestTooltipStrings():

    STRINGS = {"Spell_DariusR_Name": "Noxian Guillotine", "spell_khazixq_tooltip_0": "base", "spell_khazixq_tooltip_1": "evolved"}

    async def test_each_container_gets_what_its_tooltip_includes(self, monkeypatch):
        monkeypatch.setattr(db, "fetch_raw_champion", AsyncMock(return_value=Mock(strings=self.STRINGS)))
        document = {"champion_id": "Darius", "patch": "16.23.1", "name": "Darius",
                    **{slot: {"tooltip": ""} for slot in ("passive", "q", "w", "e", "r")},
                    "extra_abilities": [{"tooltip": "{{Spell_KhazixQ_Tooltip_@IsEvolved@}}"}]}
        document["passive"]["tooltip"] = "killed by {{Spell_DariusR_Name}}"

        changes = await MIGRATIONS["champion"][7].per_document(document)

        assert changes["passive.tooltip_strings"] == {"spell_dariusr_name": "Noxian Guillotine"}
        assert changes["q.tooltip_strings"] == {}
        assert changes["extra_abilities.0.tooltip_strings"] == {"spell_khazixq_tooltip_0": "base",
                                                                "spell_khazixq_tooltip_1": "evolved"}

    async def test_items_runes_and_summoner_spells_keep_theirs_where_the_loader_puts_the_tooltip(self, monkeypatch):
        raw = AsyncMock(return_value=Mock(strings={"item_cooldown": "(@Cooldown@s)"}))
        for fetch in ("fetch_raw_item", "fetch_raw_rune", "fetch_raw_summonerspell"):
            monkeypatch.setattr(db, fetch, raw)
        tooltip = {"tooltip": "{{ Item_Cooldown }}"}
        found = {"item_cooldown": "(@Cooldown@s)"}

        item = await MIGRATIONS["item"][3].per_document({"item_id": "3157", "patch": "16.23.1", **tooltip})
        rune = await MIGRATIONS["rune"][2].per_document({"rune_id": 8005, "patch": "16.23.1", "passive": tooltip})
        spell = await MIGRATIONS["summonerspell"][2].per_document({"key": "SummonerDot", "patch": "16.23.1", "ability": tooltip})

        assert (item, rune, spell) == ({"tooltip_strings": found}, {"passive.tooltip_strings": found},
                                       {"ability.tooltip_strings": found})

    async def test_a_document_without_raw_data_is_skipped(self, monkeypatch):
        monkeypatch.setattr(db, "fetch_raw_item", AsyncMock(return_value=None))

        with pytest.raises(SkippedDocument):
            await MIGRATIONS["item"][3].per_document({"item_id": "3157", "patch": "16.23.1", "name": "Zhonya's"})


async def test_input_bounds_become_formulas_wherever_inputs_are():
    document = {
        "_id": ObjectId(), "name": "Jinx",
        "passive": {"inputs": [{"name": "a", "min": 0.5, "max": 5.0}]},
        "e": {"inputs": [{"name": "b", "min": "GrenadeArmTime", "max": None}]},
        "extra_abilities": [{"pets": [{"passive": {"inputs": [{"name": "c", "min": 0, "max": 1234567.5}]}}]}],
    }

    changes = await MIGRATIONS["champion"][3].per_document(document)

    assert set(changes) == {"passive", "extra_abilities"}
    assert changes["passive"]["inputs"][0] | {"name": "a"} == {"name": "a", "min": "0.5", "max": "5"}
    assert changes["extra_abilities"][0]["pets"][0]["passive"]["inputs"][0]["max"] == "1234567.5"


async def test_damage_blocks_keep_working_only_against_their_trigger():
    # Before `against_trigger`, every damage block worked only against the counterpart of the rule that applied it.
    document = {
        "_id": ObjectId(), "name": "Bone Plating",
        "passive": {"buffs": [{"name": "plating", "damage_block": "30"}, {"name": "cooldown", "damage_block": None}]},
        "stats": [],
    }

    changes = await MIGRATIONS["rune"][1].per_document(document)

    assert changes == {"passive": {"buffs": [{"name": "plating", "damage_block": "30", "against_trigger": True},
                                             {"name": "cooldown", "damage_block": None}]}}


async def test_rule_cooldowns_go_but_the_abilities_keep_theirs():
    document = {
        "_id": ObjectId(), "name": "Urgot",
        "passive": {"rules": [{"trigger": "on_hit"}]},
        "w": {"cooldown": "12", "rules": [], "stages": [{"rules": [{"delay": "0", "cooldown": "0"}]}],
              "buffs": [{"rules": [{"trigger": "on_interval", "cooldown": "0"}]}]},
    }

    changes = await MIGRATIONS["champion"][9].per_document(document)

    assert changes == {"w": {"cooldown": "12", "rules": [], "stages": [{"rules": [{"delay": "0"}]}],
                             "buffs": [{"rules": [{"trigger": "on_interval"}]}]}}


class TestMigrate():

    @pytest.fixture(autouse=True)
    def database(self, monkeypatch) -> Mock:
        mock = Mock(migrate_all=AsyncMock(return_value=2), migrate_each=AsyncMock(side_effect=lambda _, __, c: len(c)),
                    fetch_documents_at_version=AsyncMock(return_value=[]))
        monkeypatch.setattr(migrations, "db", mock)
        return mock

    @pytest.fixture
    def steps(self, monkeypatch) -> dict:
        steps = {kind: [] for kind in MIGRATIONS}
        monkeypatch.setattr(migrations, "MIGRATIONS", steps)
        return steps

    @pytest.mark.asyncio
    async def test_a_plain_update_runs_once_per_step(self, database, steps):
        steps["patch"] = [Migration("v1", update={"$unset": {"a": ""}}), Migration("v2", update={"$unset": {"b": ""}})]

        result = await migrate()

        assert [call.args for call in database.migrate_all.call_args_list] == [
            ("patch", 0, {"$unset": {"a": ""}}), ("patch", 1, {"$unset": {"b": ""}})]
        assert result.migrated == {"patch v1": 2, "patch v2": 2}

    @pytest.mark.asyncio
    async def test_a_skipped_document_still_moves_to_the_next_version(self, database, steps):
        found, missing = ObjectId(), ObjectId()
        database.fetch_documents_at_version.return_value = [{"_id": found}, {"_id": missing}]

        async def per_document(document: dict) -> dict:
            if document["_id"] == missing:
                raise SkippedDocument("no raw data")
            return {"q.cast_time": "0.25"}
        steps["champion"] = [Migration("v1", per_document=per_document)]

        result = await migrate()

        database.migrate_each.assert_awaited_once_with("champion", 0, {found: {"q.cast_time": "0.25"}, missing: {}})
        assert result.warnings == ["champion v1: no raw data"]

    @pytest.mark.asyncio
    async def test_a_failed_step_stops_only_its_type(self, database, steps):
        database.migrate_all.side_effect = [RuntimeError("boom"), 4]
        steps["patch"] = [Migration("v1", update={}), Migration("v2", update={})]
        steps["item"] = [Migration("v1", update={})]

        result = await migrate()

        assert database.migrate_all.await_count == 2
        assert result.errors == ["patch v1: RuntimeError: boom"]
        assert result.migrated == {"item v1": 4}

    @pytest.mark.asyncio
    async def test_a_failed_document_is_named(self, database, steps):
        database.fetch_documents_at_version.return_value = [{"_id": ObjectId(), "name": "Veigar", "patch": "16.22.1"}]

        async def per_document(document: dict) -> dict:
            raise KeyError("q")
        steps["champion"] = [Migration("v1", per_document=per_document)]

        result = await migrate()

        assert result.errors == ["champion v1: Veigar (16.22.1): KeyError: 'q'"]
        database.migrate_each.assert_not_called()


class TestDatabase():

    @pytest.fixture
    def collection(self, monkeypatch) -> Mock:
        mock = Mock(update_many=AsyncMock(return_value=Mock(modified_count=3)),
                    bulk_write=AsyncMock(return_value=Mock(modified_count=1)))
        monkeypatch.setattr(db, "champion_collection", mock)
        return mock

    @pytest.mark.asyncio
    async def test_migrate_all_also_raises_the_version(self, collection):
        assert await db.migrate_all("champion", 0, {"$set": {"a": 1}, "$unset": {"b": ""}}) == 3

        collection.update_many.assert_awaited_once_with(
            {"schema_version": {"$in": [None, 0]}}, {"$set": {"a": 1, "schema_version": 1}, "$unset": {"b": ""}})

    @pytest.mark.asyncio
    async def test_migrate_each_writes_only_documents_still_at_the_version(self, collection):
        id_ = ObjectId()

        await db.migrate_each("champion", 1, {id_: {"q.cast_time": "0.25"}})

        write = collection.bulk_write.call_args.args[0][0]
        assert write._filter == {"_id": id_, "schema_version": 1}
        assert write._doc == {"$set": {"q.cast_time": "0.25", "schema_version": 2}}

    @pytest.mark.asyncio
    async def test_clearing_a_patch_also_removes_its_raw_data_and_checks_the_patch_itself(self, monkeypatch):
        for kind in ("champion", "item", "rune", "summonerspell", "raw_champion", "raw_item", "raw_rune",
                     "raw_summonerspell", "patch"):
            monkeypatch.setattr(db, f"{kind}_collection", Mock(
                delete_many=AsyncMock(return_value=Mock(deleted_count=1)),
                count_documents=AsyncMock(return_value=1 if kind == "patch" else 0)))  # the patch is still there

        result = await db.clear_patch("16.22.1")

        assert result["raw_champions_deleted"] == 1
        assert not result["cleanup_successful"]

    def test_inserted_documents_carry_todays_version(self):
        assert db._versioned("champion", {"name": "Veigar"})["schema_version"] == db.SCHEMA_VERSIONS["champion"]
