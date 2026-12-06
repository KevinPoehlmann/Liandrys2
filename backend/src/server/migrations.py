"""The ordered migrations per document type. A document's `schema_version` is the number of migrations it has had;
`database.SCHEMA_VERSIONS` is what the loader writes today. Run by hand (admin page) after a format change; the
loader refuses to start while documents are behind, because it would copy them forward as up to date."""
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import src.server.database as db
from src.server.loader.champion_builder import SLOTS, default_cost_resource, loaded_spells, missiles
from src.server.models.champion import RawChampion
from src.server.models.enums import ResourceType
from src.server.models.migration import MigrationResult


class SkippedDocument(Exception):
    """The document moves to the next version unchanged; the reason becomes a warning."""


@dataclass(frozen=True)
class Migration:
    description: str
    update: dict | None = None  # a plain MongoDB update for all documents at once
    per_document: Callable[[dict], Awaitable[dict]] | None = None  # the `$set` for one document, when it needs code


async def _raw_champion(document: dict) -> RawChampion:
    raw = await db.fetch_raw_champion(document["champion_id"], document["patch"])
    if raw is None:
        raise SkippedDocument(f"{document['name']} ({document['patch']}): no raw data")
    return raw


async def _champion_loader_defaults(document: dict) -> dict:
    return loader_defaults(document, await _raw_champion(document))


async def _champion_missiles(document: dict) -> dict:
    raw = await _raw_champion(document)
    return {"missiles": {name: missile.dict() for name, missile in missiles(raw.cdragon).items()}}


async def _champion_cast_times(document: dict) -> dict:
    return cast_time_defaults(document, await _raw_champion(document))


def loader_defaults(document: dict, raw: RawChampion) -> dict:
    """What `_new_ability` gives a new ability today, for the Q/W/E/R not entered yet."""
    spells = loaded_spells(raw, {slot: document[slot]["maxrank"] for slot in SLOTS})
    resource_type = ResourceType(document["resource_type"])
    changes = {}
    for slot in _not_entered(document):
        changes[f"{slot}.cast_time"] = spells[slot].cast_time
        changes[f"{slot}.cost_resource"] = default_cost_resource(resource_type, spells[slot].values.values).value
    return changes


def cast_time_defaults(document: dict, raw: RawChampion) -> dict:
    spells = loaded_spells(raw, {slot: document[slot]["maxrank"] for slot in SLOTS})
    return {f"{slot}.cast_time": spells[slot].cast_time for slot in _not_entered(document)}


def _not_entered(document: dict) -> list[str]:
    return [slot for slot in SLOTS if not document[slot].get("stages") and not document[slot].get("validated")]


MIGRATIONS: dict[str, list[Migration]] = {
    "patch": [
        Migration("Drop the unused `cached_documents`", update={"$unset": {"cached_documents": ""}}),
    ],
    "champion": [
        Migration("Loader defaults for `cost_resource` and `cast_time` (decisions \"Loader defaults for cost and "
                  "cast time\")", per_document=_champion_loader_defaults),
        Migration("`missiles` from the raw data (decisions \"Missiles\")", per_document=_champion_missiles),
        Migration("`cast_time` defaults from the InstantCast flag (decisions \"CDragon timing fields\")",
                  per_document=_champion_cast_times),
    ],
    "item": [],
    "rune": [],
    "summonerspell": [],
}


async def migrate() -> MigrationResult:
    """Every outdated document through the migrations it misses, in order. A failed step stops its type, because the
    later steps build on it; a second run continues there."""
    result = MigrationResult()
    for kind, migrations in MIGRATIONS.items():
        for version, migration in enumerate(migrations):
            try:
                count = await _run(kind, version, migration, result.warnings)
            except Exception as e:
                result.errors.append(f"{kind} v{version + 1}: {type(e).__name__}: {e}")
                break
            if count:
                result.migrated[f"{kind} v{version + 1}"] = count
    return result


async def _run(kind: str, version: int, migration: Migration, warnings: list[str]) -> int:
    if migration.update is not None:
        return await db.migrate_all(kind, version, migration.update)
    assert migration.per_document is not None
    changes = {}
    for document in await db.fetch_documents_at_version(kind, version):
        try:
            changes[document["_id"]] = await migration.per_document(document)
        except SkippedDocument as e:
            warnings.append(f"{kind} v{version + 1}: {e}")
            changes[document["_id"]] = {}
    return await db.migrate_each(kind, version, changes)
