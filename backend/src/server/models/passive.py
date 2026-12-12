from typing import ClassVar

from src.server.models.change import Change
from src.server.models.image import Image
from src.server.models.rule import Buff, Input, Rule, StatModifier, StrictModel


class Passive(StrictModel):
    name: str
    rules: list[Rule] = []
    stats: list[StatModifier] = []
    buffs: list[Buff] = []
    inputs: list[Input] = []
    blocked_by_spell_shield: bool = False  # the default for its rules (Arcane Comet yes, Liandry's no)
    assumptions: list[str] = []  # what we assumed where data was missing, shown to the user
    values: dict[str, str] = {}  # loader-owned named values (BaseDamage, TotalDamage, ...), overwritten every patch
    tooltip: str = ""  # loader-owned, Riot's text with @Name@ placeholders for the values
    tooltip_strings: dict[str, str] = {}  # loader-owned, the texts `tooltip` includes with {{ key }}, by lower-case key
    raw_stats: dict[str, str] = {}
    changes: list[Change] = []
    validated: bool = False

    # Every field is in exactly one set (tests/test_ownership.py): the admin PUT takes only HAND_MADE from the request.
    HAND_MADE: ClassVar[frozenset[str]] = frozenset({
        "rules", "stats", "buffs", "inputs", "blocked_by_spell_shield", "assumptions", "validated"})
    NESTED: ClassVar[frozenset[str]] = frozenset()
    LOADER_OWNED: ClassVar[frozenset[str]] = frozenset({"name", "values", "tooltip", "tooltip_strings", "raw_stats", "changes"})


class ChampionPassive(Passive):
    image: Image

    LOADER_OWNED: ClassVar[frozenset[str]] = Passive.LOADER_OWNED | {"image"}


class ItemPassive(Passive):
    unique: bool = False