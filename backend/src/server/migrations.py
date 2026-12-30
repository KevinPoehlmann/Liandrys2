"""The ordered migrations per document type. A document's `schema_version` is the number of migrations it has had;
`database.SCHEMA_VERSIONS` is what the loader writes today. Run by hand (admin page) after a format change; the
loader refuses to start while documents are behind, because it would copy them forward as up to date."""
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import src.server.database as db
from src.server.loader.champion_builder import (SLOTS, champion_classes, champion_stats, default_cost_resource,
                                                loaded_spells, missiles, positions, rank_levels)
from src.server.loader.champion_patcher import LOADED_SLOTS
from src.server.loader.included_texts import tooltip_strings
from src.server.loader.item_builder import item_name, limit_groups, requirements, reward_pet, shop_classes
from src.server.models.champion import RawChampion
from src.server.models.enums import ResourceType
from src.server.models.migration import MigrationResult


class SkippedDocument(Exception):
    """The document moves to the next version unchanged; the reason becomes a warning."""


class MigrationFailed(Exception):
    """A document's migration raised; the message names the document."""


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


async def _champion_gameplay_radius(document: dict) -> dict:
    raw = await _raw_champion(document)
    return {"gameplay_radius": champion_stats(raw.cdragon)["gameplay_radius"]}


async def _champion_rank_levels(document: dict) -> dict:
    raw = await _raw_champion(document)
    levels = rank_levels(raw.cdragon, {slot: document[slot]["maxrank"] for slot in SLOTS})
    return {f"{slot}.rank_levels": levels[slot] for slot in SLOTS}


async def _champion_positions_and_classes(document: dict) -> dict:
    raw = await _raw_champion(document)
    return {"positions": positions(raw.champion_data), "classes": champion_classes(raw.cdragon)}


async def _champion_cast_times(document: dict) -> dict:
    return cast_time_defaults(document, await _raw_champion(document))


async def _champion_tooltip_strings(document: dict) -> dict:
    strings = _lower_keys((await _raw_champion(document)).strings)
    paths = [*LOADED_SLOTS, *(f"extra_abilities.{index}" for index in range(len(document.get("extra_abilities") or [])))]
    return {f"{path}.tooltip_strings": tooltip_strings(_at_path(document, path).get("tooltip", ""), strings)
            for path in paths}


async def _item_tooltip_strings(document: dict) -> dict:
    raw = await db.fetch_raw_item(document["item_id"], document["patch"])
    return {"tooltip_strings": tooltip_strings(document.get("tooltip", ""), _lower_keys(_required(raw, document).strings))}


async def _item_requirements_and_groups(document: dict) -> dict:
    raw = await db.fetch_raw_item(document["item_id"], document["patch"])
    if raw is None:  # not skipped: the old string must become the new structure anyway
        return {"requirements": {"text": document.get("requirements", "")}, "limit_groups": {}}
    # The raw documents hold the groups only from this version on; until the next patch load they limit nothing.
    return {"requirements": requirements(raw.cdragon, raw.item_data).dict(), "limit_groups": limit_groups(raw.groups),
            "name": item_name(document["name"])}


async def _item_pet(document: dict) -> dict:
    raw = await db.fetch_raw_item(document["item_id"], document["patch"]) if document.get("role") == "jungle" else None
    return {"pet": reward_pet(raw.cdragon) if raw else None}


async def _item_shop_classes(document: dict) -> dict:
    raw = await db.fetch_raw_item(document["item_id"], document["patch"])
    return {"shop_classes": shop_classes(_required(raw, document).cdragon)}


async def _rune_tooltip_strings(document: dict) -> dict:
    raw = await db.fetch_raw_rune(document["rune_id"], document["patch"])
    strings = _lower_keys(_required(raw, document).strings)
    return {"passive.tooltip_strings": tooltip_strings(document["passive"].get("tooltip", ""), strings)}


async def _summonerspell_tooltip_strings(document: dict) -> dict:
    raw = await db.fetch_raw_summonerspell(document["key"], document["patch"])
    strings = _lower_keys(_required(raw, document).strings)
    return {"ability.tooltip_strings": tooltip_strings(document["ability"].get("tooltip", ""), strings)}


def _required(raw, document: dict):
    if raw is None:
        raise SkippedDocument(f"{document['name']} ({document['patch']}): no raw data")
    return raw


def _lower_keys(strings: dict[str, str]) -> dict[str, str]:
    return {key.lower(): text for key, text in strings.items()}


def _at_path(document: dict, path: str) -> dict:
    value = document
    for part in path.split("."):
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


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


def _fixed_everywhere(document: dict, fix: Callable[[dict], bool]) -> dict:
    """The `$set` of every top-level field in which `fix` changed a nested dict (in place)."""
    return {key: value for key, value in document.items() if key != "_id" and _fix_nested(value, fix)}


def _fix_nested(value, fix: Callable[[dict], bool]) -> bool:
    changed = False
    if isinstance(value, dict):
        changed = fix(value)
        for inner in value.values():
            changed = _fix_nested(inner, fix) or changed
    elif isinstance(value, list):
        for inner in value:
            changed = _fix_nested(inner, fix) or changed
    return changed


def _bounds_to_formulas(container: dict) -> bool:
    changed = False
    for declared in container.get("inputs") or []:
        for bound in ("min", "max"):
            if isinstance(declared.get(bound), (int, float)):
                declared[bound] = _formula_of(declared[bound])
                changed = True
    return changed


def _formula_of(number: float) -> str:
    return str(int(number)) if float(number).is_integer() else repr(float(number))


def _damage_block_against_trigger(buff: dict) -> bool:
    # Before the flag, every damage block worked only against the counterpart of the rule that applied it.
    if buff.get("damage_block") is None or "against_trigger" in buff:
        return False
    buff["against_trigger"] = True
    return True


def _drop_rule_cooldowns(container: dict) -> bool:
    rules = [rule for rule in container.get("rules") or [] if "cooldown" in rule]
    for rule in rules:
        del rule["cooldown"]
    return bool(rules)


async def _input_bounds_as_formulas(document: dict) -> dict:
    return _fixed_everywhere(document, _bounds_to_formulas)


async def _damage_blocks_against_trigger(document: dict) -> dict:
    return _fixed_everywhere(document, _damage_block_against_trigger)


async def _without_rule_cooldowns(document: dict) -> dict:
    return _fixed_everywhere(document, _drop_rule_cooldowns)


INPUT_BOUNDS = Migration("`Input.min`/`max` as formulas (decisions \"Buffs, stats and formulas\")",
                         per_document=_input_bounds_as_formulas)
DAMAGE_BLOCK_AGAINST = Migration("`Buff.against_trigger` for the damage blocks entered before it (decisions \"Review of "
                                 "simulation.py\")", per_document=_damage_blocks_against_trigger)
RULE_COOLDOWNS = Migration("Drop the unused `Rule.cooldown` (decisions \"Damage modifiers\")",
                           per_document=_without_rule_cooldowns)

# The raw documents of older loads lack the shared texts (Item_Cooldown); those come with the next patch.
TOOLTIP_STRINGS = "`tooltip_strings` from the raw data (decisions \"Setup panel\")"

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
        INPUT_BOUNDS,
        DAMAGE_BLOCK_AGAINST,
        Migration("`gameplay_radius` from the raw data (decisions \"Distance and hitboxes\")",
                  per_document=_champion_gameplay_radius),
        Migration("`rank_levels` from the raw data (decisions \"Ability points\")", per_document=_champion_rank_levels),
        Migration(TOOLTIP_STRINGS, per_document=_champion_tooltip_strings),
        Migration("`positions` and `classes` from the raw data (decisions \"Champion filter\")",
                  per_document=_champion_positions_and_classes),
        RULE_COOLDOWNS,
    ],
    "item": [
        INPUT_BOUNDS,
        DAMAGE_BLOCK_AGAINST,
        Migration("`role` for the role quest rewards, none before them (decisions \"Role quests\")",
                  update={"$set": {"role": None}}),
        Migration(TOOLTIP_STRINGS, per_document=_item_tooltip_strings),
        Migration("`requirements` as a structure, `limit_groups`, names without markup (decisions \"Item and summoner "
                  "spell picking\")", per_document=_item_requirements_and_groups),
        Migration("`pet` for the jungle rewards (decisions \"Item and summoner spell picking\")", per_document=_item_pet),
        RULE_COOLDOWNS,
        Migration("`shop_classes` from the raw data (decisions \"UI polish\")", per_document=_item_shop_classes),
    ],
    "rune": [INPUT_BOUNDS, DAMAGE_BLOCK_AGAINST, Migration(TOOLTIP_STRINGS, per_document=_rune_tooltip_strings),
             RULE_COOLDOWNS],
    "summonerspell": [INPUT_BOUNDS, DAMAGE_BLOCK_AGAINST,
                      Migration(TOOLTIP_STRINGS, per_document=_summonerspell_tooltip_strings),
                      Migration("`upgrade_of` and `pet` for Smite's upgrades, none before them (decisions \"Smite "
                                "upgrades\")", update={"$set": {"upgrade_of": None, "pet": None}}),
                      RULE_COOLDOWNS],
}


async def migrate() -> MigrationResult:
    """Every outdated document through the migrations it misses, in order. A failed step stops its type, because the
    later steps build on it; a second run continues there."""
    result = MigrationResult()
    for kind, migrations in MIGRATIONS.items():
        for version, migration in enumerate(migrations):
            try:
                count = await _run(kind, version, migration, result.warnings)
            except MigrationFailed as e:
                result.errors.append(f"{kind} v{version + 1}: {e}")
                break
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
        except Exception as e:
            # The step stops before writing anything, so every rerun fails here; the name says what to fix.
            raise MigrationFailed(f"{document.get('name', document['_id'])} ({document.get('patch')}): "
                                  f"{type(e).__name__}: {e}") from e
    return await db.migrate_each(kind, version, changes)
