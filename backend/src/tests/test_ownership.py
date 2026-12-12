import pytest

from src.server.models.ability import Ability, ChampionAbility, ExtraAbility
from src.server.models.champion import Champion, NewChampion
from src.server.models.item import Item, NewItem
from src.server.models.ownership import editor_schema, hand_made_tag, with_hand_made
from src.server.models.passive import ChampionPassive, ItemPassive, Passive
from src.server.models.rule import ApplyBuffProps
from src.server.models.rune import NewRune
from src.server.models.summonerspell import NewSummonerspell
from src.tests.test_routes import load


@pytest.mark.parametrize("model", [Ability, NewSummonerspell, Passive, NewRune, NewItem, ChampionAbility, ExtraAbility,
                                   ChampionPassive, NewChampion])
def test_every_field_has_exactly_one_owner(model):
    """A new field nobody assigned would be dropped by the admin PUT (or, unlisted as loader-owned, overwrite a hotfix)."""
    owners = [model.HAND_MADE, model.NESTED, set(getattr(model, "NESTED_BY_KEY", {})), model.LOADER_OWNED]

    assert sum(len(owner) for owner in owners) == len(set().union(*owners))
    assert set().union(*owners) == set(model.__fields__)


def read_only(schema: dict, definition: str | None = None) -> set[str]:
    properties = (schema["definitions"][definition] if definition else schema)["properties"]
    return {name for name, hints in properties.items() if hints.get("readOnly")}


def test_the_editor_schema_marks_what_the_loader_owns():
    schema = editor_schema(Champion)

    assert read_only(schema) == {Champion.__fields__[name].alias for name in Champion.LOADER_OWNED}
    assert read_only(schema, "ChampionAbility") == ChampionAbility.LOADER_OWNED
    # An extra ability's maxrank is hand-made; its key is its identity, set when the editor adds it.
    assert read_only(schema, "ExtraAbility") == ExtraAbility.LOADER_OWNED | {"key"}
    assert not read_only(schema, "Rule")


def test_in_a_container_taken_whole_only_the_dropped_loader_data_is_fixed():
    schema = editor_schema(Item)

    assert "values" in read_only(schema)
    # The editor may add or drop a passive and names it; the numbers live on the item.
    assert read_only(schema, "ItemActive") == {"values", "tooltip", "tooltip_strings", "dash_hint", "raw_stats", "changes"}
    assert read_only(schema, "ItemPassive") == {"values", "tooltip", "tooltip_strings", "raw_stats", "changes"}


def test_a_container_taken_whole_brings_no_loader_data():
    stored = Item.parse_obj(load("test_group/items/sheen.json"))
    sent = stored.copy(deep=True)
    sent.passives[0].values = {"SpellbladeDamage": "999"}
    sent.passives[0].name = "Spellblade, renamed by hand"
    sent.passives.append(ItemPassive(name="Added by hand", tooltip="from the request"))

    merged = with_hand_made(stored, sent)

    assert [passive.values for passive in merged.passives] == [{}, {}]
    assert merged.passives[1].tooltip == ""
    assert [passive.name for passive in merged.passives] == ["Spellblade, renamed by hand", "Added by hand"]


def test_the_editor_schema_adds_what_pydantic_leaves_out():
    definitions = editor_schema(Champion)["definitions"]

    assert definitions["Rule"]["properties"]["trigger"]["nullable"]
    assert "nullable" not in definitions["Rule"]["properties"]["delay"]
    assert "q" in definitions["Buff"]["properties"]["replaces"]["propertyNames"]["enum"]
    assert "nullable" not in Champion.schema()["definitions"]["Rule"]["properties"]["trigger"]  # Pydantic's cache


def test_formulas_and_buff_names_carry_a_format_for_the_editor():
    definitions = editor_schema(Champion)["definitions"]

    assert definitions["Rule"]["properties"]["cast_cooldown"]["format"] == "formula"  # optional too
    assert definitions["Pet"]["properties"]["stats"]["additionalProperties"]["format"] == "formula"
    assert definitions["ApplyBuffProps"]["properties"]["buff"]["format"] == "buff"
    assert "format" not in definitions["Buff"]["properties"]["name"]


def test_marked_strings_stay_plain_strings():
    props = ApplyBuffProps(buff="hunted", target="enemy", stacks="2")

    assert type(props.buff) is str and type(props.stacks) is str


def test_the_tag_changes_with_the_hand_made_part_and_validation_only(load_champion):
    stored = load_champion("riven")
    hotfixed, edited, validated = (stored.copy(deep=True) for _ in range(3))
    hotfixed.q.values, hotfixed.hp, hotfixed.patch = {"BaseDamage": "999"}, 1.0, "16.24.1"
    edited.q.assumptions = ["edited by hand"]
    validated.q.validated = not stored.q.validated

    assert hand_made_tag(hotfixed) == hand_made_tag(stored)
    assert hand_made_tag(edited) != hand_made_tag(stored)
    assert hand_made_tag(validated) != hand_made_tag(stored)
