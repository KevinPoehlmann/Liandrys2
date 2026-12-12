from datetime import datetime
from typing import ClassVar

from pydantic import BaseModel, Field, root_validator

from src.server.models.change import Change
from src.server.models.ability import ItemActive
from src.server.models.passive import ItemPassive
from src.server.models.image import Image
from src.server.models.pydanticid import PydanticObjectId

from src.server.models.enums import ItemClass, Map, Role, Stat




class NewItem(BaseModel):
    item_id: str
    name: str
    patch: str
    gold: int
    into: list[str]
    from_: list[str]
    class_: ItemClass = ItemClass.NONE
    role: Role | None = None  # a role quest reward's role
    validated: bool = True  # computed from the active and passives, stored for the lists
    stats: dict[Stat, float] = {}
    masterwork: dict[Stat, float] = {}

    active: ItemActive | None = None
    passives: list[ItemPassive] = []
    limitations: str = ""
    requirements: str = ""
    maps: list[Map] = []
    values: dict[str, str] = {}  # loader-owned named values, shared by the active and the passives (SpellbladeDamage)
    tooltip: str = ""  # loader-owned, Riot's text with @Name@ placeholders for the values
    tooltip_strings: dict[str, str] = {}  # loader-owned, the texts `tooltip` includes with {{ key }}, by lower-case key

    changes: list[Change] = []

    image: Image

    # The loader creates the active and the passives once (from Module:ItemData) and then only adds new ones; what is
    # in them is hand-made, their values live on the item. So both are taken whole, which also lets the editor add or
    # remove a passive the wiki lacks or dropped.
    HAND_MADE: ClassVar[frozenset[str]] = frozenset({"active", "passives"})
    NESTED: ClassVar[frozenset[str]] = frozenset()
    LOADER_OWNED: ClassVar[frozenset[str]] = frozenset({
        "item_id", "name", "patch", "gold", "into", "from_", "class_", "role", "validated", "stats", "masterwork",
        "limitations", "requirements", "maps", "values", "tooltip", "tooltip_strings", "changes", "image"})

    @property
    def containers(self) -> list[ItemActive | ItemPassive]:
        return [*([self.active] if self.active else []), *self.passives]

    def refresh_validated(self) -> None:
        # An item with only stats has nothing to enter by hand.
        self.validated = all(container.validated for container in self.containers)

class Item(NewItem):
    id: PydanticObjectId = Field(..., alias="_id")

    class Config:
        allow_population_by_field_name = True


class ShortItem(BaseModel):
    id: PydanticObjectId = Field(..., alias="_id")
    item_id: str
    name: str
    gold: int
    class_: ItemClass
    role: Role | None = None
    active: bool
    validated: bool
    maps: list[Map]
    stats: dict[Stat, float] = {}
    image: Image

    @root_validator(pre=True)
    def convert_active_to_bool(cls, values):
        values["active"] = bool(values.get("active"))
        return values


class RawItem(BaseModel):
    """Everything the loader downloaded for one item and patch, unchanged. Never read by the user API."""
    item_id: str
    patch: str
    build: str
    fetched_at: datetime
    cdragon: dict  # the item's record in items.cdtb.bin.json; untyped on purpose like RawChampion.cdragon
    active: dict | None = None  # the record of the spell it names (spellName), often a dummy; cast time and range
    strings: dict[str, str] = {}  # its entries from lol.stringtable.json (name, tooltips)
    item_data: dict = {}  # its entry in the wiki's Module:ItemData/data, references resolved (class, effects)
