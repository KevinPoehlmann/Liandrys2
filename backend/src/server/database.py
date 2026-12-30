import asyncio
import logging
import os
from urllib.parse import quote_plus

from bson import ObjectId
from motor.core import AgnosticCollection, AgnosticDatabase
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase, AsyncIOMotorCollection
from pymongo import UpdateOne
from pymongo.collation import Collation
from pymongo.errors import DuplicateKeyError, InvalidURI
from pymongo.results import UpdateResult

from src.server.models.patch import NewPatch, Patch
from src.server.models.champion import NewChampion, Champion, RawChampion, ShortChampion
from src.server.models.item import NewItem, Item, RawItem, ShortItem
from src.server.models.rune import NewRune, RawRune, Rune, ShortRune
from src.server.models.summonerspell import NewSummonerspell, RawSummonerspell, Summonerspell, ShortSummonerspell
from src.server.models.enums import Map




patch_logger = logging.getLogger("liandrys.patch")

# Patches are strings, so without numeric ordering "15.9.1" sorts after "15.10.1".
PATCH_ORDER = {"sort": [("patch", -1)], "collation": Collation(locale="en", numericOrdering=True)}
LIVE = {"preview": {"$ne": True}}  # documents from before the field count as live


def connect_database() -> AgnosticDatabase:
    host = os.getenv("MONGODB_HOST", "")
    user = os.getenv("MONGODB_USER", "")
    password = os.getenv("MONGODB_PASSWORD", "")
    port = os.getenv("MONGODB_PORT", "")

    if not all([host, user, password, port]):
        connection = "mongodb://localhost:27017"
    else:
        connection = f"mongodb://{quote_plus(user)}:{quote_plus(password)}@{host}:{port}"
    
    client = AsyncIOMotorClient(connection)

    database = client.liandrys
    return database


async def setup_indexes() -> None:
    await _unique_index(patch_collection, ["patch"], "patch_index")
    await _unique_index(champion_collection, ["name", "patch"], "champion_index")
    await _unique_index(item_collection, ["item_id", "patch"], "item_index")
    await _unique_index(rune_collection, ["name", "patch"], "rune_index")
    await _unique_index(summonerspell_collection, ["key", "patch"], "summonerspell_index")
    await _unique_index(raw_champion_collection, ["champion_id", "patch"], "raw_champion_index")
    await _unique_index(raw_summonerspell_collection, ["key", "patch"], "raw_summonerspell_index")
    await _unique_index(raw_item_collection, ["item_id", "patch"], "raw_item_index")
    await _unique_index(raw_rune_collection, ["rune_id", "patch"], "raw_rune_index")


async def _unique_index(collection: AgnosticCollection, fields: list[str], name: str) -> None:
    keys = [(field, 1) for field in fields]
    existing = (await collection.index_information()).get(name)
    if existing and existing["key"] != keys:
        # Until 16.23 the hotfix was part of every key; a hotfix now overwrites its patch.
        await collection.drop_index(name)
    try:
        await collection.create_index(keys, unique=True, name=name)
    except DuplicateKeyError:
        patch_logger.error(f"[DB] {collection.name} has several documents per {fields} (old hotfix copies), "
                           f"index {name} not created. Clear the old patches.")



database = connect_database()

patch_collection: AgnosticCollection = database.patches
champion_collection: AgnosticCollection = database.champions
item_collection: AgnosticCollection = database.items
rune_collection: AgnosticCollection = database.runes
summonerspell_collection: AgnosticCollection = database.summonerspells
raw_champion_collection: AgnosticCollection = database.raw_champions
raw_summonerspell_collection: AgnosticCollection = database.raw_summonerspells
raw_item_collection: AgnosticCollection = database.raw_items
raw_rune_collection: AgnosticCollection = database.raw_runes


#------------------Schema versions----------------------------------------

SCHEMA_VERSION = "schema_version"
# What the loader writes today: one higher with every migration in `migrations.py` (a test checks it).
SCHEMA_VERSIONS = {"patch": 1, "champion": 10, "item": 8, "rune": 4, "summonerspell": 5}


def _collection(kind: str) -> AgnosticCollection:
    return {"patch": patch_collection, "champion": champion_collection, "item": item_collection,
            "rune": rune_collection, "summonerspell": summonerspell_collection}[kind]


def _versioned(kind: str, document: dict) -> dict:
    return document | {SCHEMA_VERSION: SCHEMA_VERSIONS[kind]}


def _at_version(version: int) -> dict:
    # Documents from before the versioning have no field; `None` matches a missing field too.
    return {SCHEMA_VERSION: {"$in": [None, 0]}} if version == 0 else {SCHEMA_VERSION: version}


def _older_than(version: int) -> dict:
    return {"$or": [{SCHEMA_VERSION: None}, {SCHEMA_VERSION: {"$lt": version}}]}


async def count_outdated_documents() -> dict[str, int]:
    """Per type, the documents the migration hasn't brought to today's version yet."""
    async def count(kind: str) -> int:
        version = SCHEMA_VERSIONS[kind]
        return await _collection(kind).count_documents(_older_than(version)) if version else 0
    counts = await asyncio.gather(*(count(kind) for kind in SCHEMA_VERSIONS))
    return dict(zip(SCHEMA_VERSIONS, counts))


async def fetch_documents_at_version(kind: str, version: int) -> list[dict]:
    return [document async for document in _collection(kind).find(_at_version(version))]


async def migrate_all(kind: str, version: int, update: dict) -> int:
    """One `update_many` over every document at `version`, which also moves them to the next."""
    update = update | {"$set": update.get("$set", {}) | {SCHEMA_VERSION: version + 1}}
    result = await _collection(kind).update_many(_at_version(version), update)
    return result.modified_count


async def migrate_each(kind: str, version: int, changes: dict[ObjectId, dict]) -> int:
    """One `$set` per document (an empty one only moves it to the next version), sent as one bulk write."""
    if not changes:
        return 0
    writes = [UpdateOne({"_id": id_} | _at_version(version), {"$set": fields | {SCHEMA_VERSION: version + 1}})
              for id_, fields in changes.items()]
    result = await _collection(kind).bulk_write(writes, ordered=False)
    return result.modified_count





def _patch_collections() -> dict[str, AgnosticCollection]:
    return {"champions": champion_collection, "items": item_collection, "runes": rune_collection,
            "summonerspells": summonerspell_collection, "raw_champions": raw_champion_collection,
            "raw_items": raw_item_collection, "raw_runes": raw_rune_collection,
            "raw_summonerspells": raw_summonerspell_collection, "patch": patch_collection}


async def clear_patch(patch: str) -> dict[str, int | bool]:
    """Every document of the patch, its raw data and the patch itself."""
    collections = _patch_collections()
    query = {"patch": patch}
    deleted = await asyncio.gather(*(collection.delete_many(query) for collection in collections.values()))
    left = await asyncio.gather(*(collection.count_documents(query) for collection in collections.values()))
    return ({f"{name}_deleted": result.deleted_count for name, result in zip(collections, deleted)}
            | {"cleanup_successful": not any(left)})


#------------------Patch--------------------------------------------------

def patch_document(patch: NewPatch) -> dict:
    # MongoDB only takes string keys; reading the document turns the tree ids back into ints.
    document = patch.dict(exclude={"id"})
    document["rune_trees"] = {str(tree_id): tree for tree_id, tree in document["rune_trees"].items()}
    return _versioned("patch", document)


async def add_patch(patch: NewPatch) -> str:
    result = await patch_collection.insert_one(patch_document(patch))
    return result.inserted_id


async def upsert_patch(patch: NewPatch) -> str:
    result = await patch_collection.update_one(
        {"patch": patch.patch},
        {"$set": patch_document(patch)},
        upsert=True
    )

    if result.upserted_id:
        return result.upserted_id
    else:
        doc = await patch_collection.find_one({"patch": patch.patch})
        assert doc is not None
        return doc["_id"]


async def fetch_patch_latest() -> Patch | None:
    """The latest live patch; the PBE preview is newer, but no patch builds on it."""
    document = await patch_collection.find_one(LIVE, **PATCH_ORDER)
    if not document:
        return None
    return Patch(**document)


async def fetch_patch_before(patch: str) -> Patch | None:
    """The live patch a patch was patched forward from; the collation makes `$lt` numeric too."""
    document = await patch_collection.find_one(LIVE | {"patch": {"$lt": patch}}, **PATCH_ORDER)
    return Patch(**document) if document else None


# A champion's patch changes sit on the champion and on each of its containers.
CHAMPION_CHANGED = {"$or": [{f"{field}.0": {"$exists": True}} for field in (
    "changes", "passive.changes", "q.changes", "w.changes", "e.changes", "r.changes", "extra_abilities.changes")]}
CHANGED = {"changes.0": {"$exists": True}}


async def count_patch_documents(patch: str, keys: dict[str, list] | None = None) -> dict[str, int]:
    """The patch's loaded and changed counters, counted from its documents: a resumed or killed run counts right.
    With `keys` (per type: champion ids, item ids, summoner spell keys, rune (id, shard row) pairs) only those
    objects count; an earlier run of the patch with other lists (Module:ItemData down) may have left others."""
    collections = {"champion": (champion_collection, CHAMPION_CHANGED), "item": (item_collection, CHANGED),
                   "rune": (rune_collection, CHANGED), "summonerspell": (summonerspell_collection, CHANGED)}
    counts = {}
    for type_, (collection, changed) in collections.items():
        query = {"$and": [{"patch": patch}, _keys_query(type_, keys[type_])]} if keys else {"patch": patch}
        counts[f"loaded_{type_}_count"] = await collection.count_documents(query)
        counts[f"changed_{type_}_count"] = await collection.count_documents({"$and": [query, changed]})
    return counts


def _keys_query(type_: str, keys: list) -> dict:
    if type_ == "rune":
        # A stat shard has one document per row; a tree rune has one, whatever its row.
        trees = [rune_id for rune_id, row in keys if row is None]
        return {"$or": [{"rune_id": {"$in": trees}}]
                       + [{"rune_id": rune_id, "row": row} for rune_id, row in keys if row is not None]}
    field = {"champion": "champion_id", "item": "item_id", "summonerspell": "key"}[type_]
    return {field: {"$in": list(keys)}}


async def fetch_live_patch_names() -> list[str]:
    """Oldest first; the order a document's versions are patched forward in."""
    cursor = patch_collection.find(LIVE, {"patch": 1}, sort=[("patch", 1)], collation=PATCH_ORDER["collation"])
    return [document["patch"] async for document in cursor]


async def fetch_previews() -> list[Patch]:
    return [Patch(**document) async for document in patch_collection.find({"preview": True}, **PATCH_ORDER)]


async def fetch_patch_by_name(patch: str) -> Patch | None:
    document = await patch_collection.find_one({"patch": patch})
    return Patch(**document) if document else None


async def fetch_patch_by_id(id_) -> Patch | None:
    patch = await patch_collection.find_one({"_id": ObjectId(id_)})
    if patch:
        return Patch(**patch)
    return None
        
    
async def fetch_patch_all() -> list[Patch]:
    patch_list = []
    cursor = patch_collection.find(**PATCH_ORDER)
    async for document in cursor:
        patch = Patch(**document)
        patch_list.append(patch)
    return patch_list


async def clear_patches_collection() -> bool:
    await patch_collection.delete_many({})
    return True




#--------Champion-----------------------------


async def upsert_raw_champion(raw: RawChampion) -> None:
    # A reload of the same patch (hotfix build, newer wiki revision) replaces the old download.
    key = {"champion_id": raw.champion_id, "patch": raw.patch}
    await raw_champion_collection.replace_one(key, raw.dict(), upsert=True)


async def fetch_raw_champion(champion_id: str, patch: str) -> RawChampion | None:
    document = await raw_champion_collection.find_one({"champion_id": champion_id, "patch": patch})
    return RawChampion.parse_obj(document) if document else None



async def add_champion(champion: NewChampion) -> str:
    document = _versioned("champion", champion.dict())
    result = await champion_collection.insert_one(document)
    return result.inserted_id


async def exists_champion_by_name(name: str, patch: str) -> bool:
    count = await champion_collection.count_documents({"name": name, "patch": patch}, limit=1)
    return count > 0


async def fetch_champions_by_patch(patch: str) -> list[Champion]:
    champions = []
    cursor = champion_collection.find(
        {"patch": patch},
        sort=[("name", 1)])
    async for document in cursor:
        champion = Champion.parse_obj(document)
        champions.append(champion)
    return champions


def _resolve_stage_images(champion: dict) -> None:
    """Stages store only their icon's key; the lists carry the image it points to."""
    icons = champion.get("icons", {})
    for slot in ("q", "w", "e", "r"):
        champion[slot]["stage_images"] = [icons.get(stage.get("icon")) for stage in champion[slot].get("stages", [])]


async def fetch_short_champions_by_patch(patch: str) -> list[ShortChampion]:
    champions = []
    cursor = champion_collection.find(
        {"patch": patch},
        {
            "_id": 1,
            "name": 1,
            "key": 1,
            "champion_id": 1,
            "positions": 1,
            "classes": 1,
            "range_type": 1,
            "validated": 1,
            "image": 1,
            "splash": 1,
            "icons": 1,
            "passive.name": 1,
            "passive.image": 1,
            "q.name": 1,
            "q.maxrank": 1,
            "q.rank_levels": 1,
            "q.free_rank_levels": 1,
            "q.image": 1,
            "q.stages.icon": 1,
            "q.validated": 1,
            "w.name": 1,
            "w.maxrank": 1,
            "w.rank_levels": 1,
            "w.free_rank_levels": 1,
            "w.image": 1,
            "w.stages.icon": 1,
            "w.validated": 1,
            "e.name": 1,
            "e.maxrank": 1,
            "e.rank_levels": 1,
            "e.free_rank_levels": 1,
            "e.image": 1,
            "e.stages.icon": 1,
            "e.validated": 1,
            "r.name": 1,
            "r.maxrank": 1,
            "r.rank_levels": 1,
            "r.free_rank_levels": 1,
            "r.image": 1,
            "r.stages.icon": 1,
            "r.validated": 1
        }
,
        sort=[("name", 1)])
    async for document in cursor:
        _resolve_stage_images(document)
        champion = ShortChampion(**document)
        champions.append(champion)
    return champions


async def fetch_champion_by_id(id_: str) -> Champion | None:
    document = await champion_collection.find_one({"_id":ObjectId(id_)})
    if document:
        champion = Champion.parse_obj(document)
        return champion
    return None


async def fetch_champion_versions(champion_id: str) -> list[Champion]:
    """The champion in every patch, unordered."""
    return [Champion.parse_obj(document) async for document in champion_collection.find({"champion_id": champion_id})]


async def update_champion(champion: Champion) -> UpdateResult:
    result = await champion_collection.update_one({"_id":ObjectId(champion.id)}, {"$set": champion.dict(exclude={"id"})})
    return result



#--------Item-----------------------------


async def upsert_raw_item(raw: RawItem) -> None:
    key = {"item_id": raw.item_id, "patch": raw.patch}
    await raw_item_collection.replace_one(key, raw.dict(), upsert=True)


async def fetch_raw_item(item_id: str, patch: str) -> RawItem | None:
    document = await raw_item_collection.find_one({"item_id": item_id, "patch": patch})
    return RawItem.parse_obj(document) if document else None


async def add_item(item: NewItem) -> str:
    document = _versioned("item", item.dict())
    result = await item_collection.insert_one(document)
    return result.inserted_id


async def exists_item_by_item_id(item_id: str, patch: str) -> bool:
    count = await item_collection.count_documents({"item_id": item_id, "patch": patch}, limit=1)
    return count > 0


async def fetch_items_by_patch(patch: str) -> list[Item]:
    items = []
    cursor = item_collection.find(
        {"patch": patch},
        sort=[("name", 1)])
    async for document in cursor:
        item = Item.parse_obj(document)
        items.append(item)
    return items


async def fetch_short_items_by_patch(patch: str, map: Map | None = None) -> list[ShortItem]:
    query = {"patch": patch}
    if map:
        query["maps"] = map.value

    cursor = item_collection.find(
        query,
        {"_id": 1, "item_id": 1, "name": 1, "gold": 1, "active": 1, "class_": 1, "shop_classes": 1, "role": 1,
         "validated": 1, "maps": 1,
         "stats": 1, "limit_groups": 1, "requirements": 1, "pet": 1, "into": 1, "from_": 1, "image": 1},
        sort=[("name", 1)])
    items = [ShortItem(**doc) async for doc in cursor]
    return items


async def fetch_item_by_id(id_: str) -> Item | None:
    document = await item_collection.find_one({"_id":ObjectId(id_)})
    if document:
        return Item.parse_obj(document)
    return None


async def fetch_item_versions(item_id: str) -> list[Item]:
    return [Item.parse_obj(document) async for document in item_collection.find({"item_id": item_id})]


async def update_item(item: Item):
    result = await item_collection.update_one({"_id":ObjectId(item.id)}, {"$set": item.dict(exclude={"id"})})
    return result


#--------Rune-----------------------------


async def add_rune(rune: NewRune) -> str:
    document = _versioned("rune", rune.dict())
    result = await rune_collection.insert_one(document)
    return result.inserted_id


async def exists_rune(rune_id: int, patch: str, row: int | None = None) -> bool:
    """`row` only for a stat shard, which has one document per row."""
    query = {"rune_id": rune_id, "patch": patch} | ({"row": row} if row is not None else {})
    count = await rune_collection.count_documents(query, limit=1)
    return count > 0


async def upsert_raw_rune(raw: RawRune) -> None:
    key = {"rune_id": raw.rune_id, "patch": raw.patch}
    await raw_rune_collection.replace_one(key, raw.dict(), upsert=True)


async def fetch_raw_rune(rune_id: int, patch: str) -> RawRune | None:
    document = await raw_rune_collection.find_one({"rune_id": rune_id, "patch": patch})
    return RawRune.parse_obj(document) if document else None


async def fetch_runes_by_patch(patch: str) -> list[Rune]:
    runes = []
    cursor = rune_collection.find(
        {"patch": patch},
        sort=[("name", 1)])
    async for document in cursor:
        rune = Rune.parse_obj(document)
        runes.append(rune)
    return runes


async def fetch_short_runes_by_patch(patch: str) -> list[ShortRune]:
    runes = []
    cursor = rune_collection.find(
        {"patch": patch},
        {"_id": 1, "rune_id": 1, "name": 1, "tree": 1, "tree_id": 1, "row": 1, "slot": 1, "validated": 1, "image": 1},
        sort=[("name", 1)])
    async for document in cursor:
        rune = ShortRune(**document)
        runes.append(rune)
    return runes


async def fetch_rune_by_id(id_: str) -> Rune | None:
    document = await rune_collection.find_one({"_id":ObjectId(id_)})
    if document:
        return Rune.parse_obj(document)
    return None


async def fetch_rune_versions(rune_id: int, row: int | None = None) -> list[Rune]:
    """`row` only for a stat shard, which has one document per row."""
    cursor = rune_collection.find({"rune_id": rune_id} | ({"row": row} if row is not None else {}))
    return [Rune.parse_obj(document) async for document in cursor]


async def update_rune(rune: Rune):
    result = await rune_collection.update_one({"_id":ObjectId(rune.id)}, {"$set": rune.dict(exclude={"id"})})
    return result


#--------Summonerspell-----------------------------


async def upsert_raw_summonerspell(raw: RawSummonerspell) -> None:
    key = {"key": raw.key, "patch": raw.patch}
    await raw_summonerspell_collection.replace_one(key, raw.dict(), upsert=True)


async def fetch_raw_summonerspell(key: str, patch: str) -> RawSummonerspell | None:
    document = await raw_summonerspell_collection.find_one({"key": key, "patch": patch})
    return RawSummonerspell.parse_obj(document) if document else None


async def add_summonerspell(summonerspell: NewSummonerspell) -> str:
    document = _versioned("summonerspell", summonerspell.dict())
    result = await summonerspell_collection.insert_one(document)
    return result.inserted_id


async def exists_summonerspell_by_key(key: str, patch: str) -> bool:
    count = await summonerspell_collection.count_documents({"key": key, "patch": patch}, limit=1)
    return count > 0


async def fetch_summonerspells_by_patch(patch: str) -> list[Summonerspell]:
    summonerspells = []
    cursor = summonerspell_collection.find(
        {"patch": patch},
        sort=[("name", 1)])
    async for document in cursor:
        summonerspell = Summonerspell.parse_obj(document)
        summonerspells.append(summonerspell)
    return summonerspells


async def fetch_short_summonerspells_by_patch(patch: str, map: Map | None = None) -> list[ShortSummonerspell]:
    query = {"patch": patch}
    if map:
        query["maps"] = map.value

    cursor = summonerspell_collection.find(
        query,
        {"_id": 1, "key": 1, "name": 1, "upgrade_of": 1, "pet": 1, "validated": 1, "maps": 1, "image": 1},
        sort=[("name", 1)])
    summonerspells = [ShortSummonerspell(**doc) async for doc in cursor]
    return summonerspells


async def fetch_summonerspell_by_id(id_: str) -> Summonerspell | None:
    document = await summonerspell_collection.find_one({"_id":ObjectId(id_)})
    if document:
        return Summonerspell.parse_obj(document)
    return None
    

async def fetch_summonerspell_versions(key: str) -> list[Summonerspell]:
    return [Summonerspell.parse_obj(document) async for document in summonerspell_collection.find({"key": key})]


async def update_summonerspell(summonerspell: Summonerspell):
    result = await summonerspell_collection.update_one({"_id":ObjectId(summonerspell.id)}, {"$set": summonerspell.dict(exclude={"id"})})
    return result