from datetime import datetime
from typing import ClassVar

from pydantic import BaseModel, Field, validator

from src.server.models.change import Change
from src.server.models.ability import ChampionAbility, ExtraAbility, ShortChampionAbility
from src.server.models.passive import ChampionPassive
from src.server.models.missile import Missile
from src.server.models.pet import PetRecord
from src.server.models.image import Image

from .pydanticid import PydanticObjectId

from src.server.models.enums import DEFAULT_GAMEPLAY_RADIUS, AdaptiveType, ChampionClass, RangeType, ResourceType, Role




class NewChampion(BaseModel):
    key: str
    name: str
    champion_id: str
    patch: str
    last_changed: str | None = None  # the old wiki scraper's "last changed"; Module:ChampionData will fill it
    positions: list[Role] = []  # the client's position filter, main position first
    classes: list[ChampionClass] = []  # main class first

    range_type: RangeType
    adaptive_type: AdaptiveType | None = None  # None only in documents loaded before the loader read it
    resource_type: ResourceType
    hp: float
    hp_per_lvl: float
    ad: float
    ad_per_lvl: float
    mana: float
    mana_per_lvl: float
    movementspeed: float
    armor: float
    armor_per_lvl: float
    mr: float
    mr_per_lvl: float
    attackrange: float
    hp_regen: float
    hp_regen_per_lvl: float
    mana_regen: float
    mana_regen_per_lvl: float
    attackspeed: float
    attackspeed_ratio: float
    attackspeed_per_lvl: float
    crit_damage: float = 2.0  # Ashe 1.0; the default keeps documents from before the field loadable
    attack_windup: float
    windup_modifier: float
    missile_speed: float
    # Ranges count from this edge (wiki "Unit radius"); a missile hits when it touches it. Most champions have 65.
    gameplay_radius: float = DEFAULT_GAMEPLAY_RADIUS

    passive: ChampionPassive
    q: ChampionAbility
    w: ChampionAbility
    e: ChampionAbility
    r: ChampionAbility
    extra_abilities: list[ExtraAbility] = []
    # Loader-owned, per CommunityDragon character a pet names (`Pet.character`); fetched only for pets already entered.
    pet_records: dict[str, PetRecord] = {}
    missiles: dict[str, Missile] = {}  # loader-owned, by CDragon spell name (AhriQMissile); rules name them in `missile`

    validated: bool = False
    changes: list[Change] = []

    image: Image
    splash: Image | None = None  # loader-owned: the base skin's splash art, a background for the champion's page
    icons: dict[str, Image] = {}  # loader-owned: every icon of the champion's spells, for stages and extra abilities

    # Extra abilities are matched by `key`, so the editor can add or remove one without undoing the loader's part.
    HAND_MADE: ClassVar[frozenset[str]] = frozenset()
    NESTED: ClassVar[frozenset[str]] = frozenset({"passive", "q", "w", "e", "r"})
    NESTED_BY_KEY: ClassVar[dict[str, str]] = {"extra_abilities": "key"}
    LOADER_OWNED: ClassVar[frozenset[str]] = frozenset({
        "key", "name", "champion_id", "patch", "last_changed", "positions", "classes", "range_type", "adaptive_type", "resource_type", "hp", "hp_per_lvl", "ad",
        "ad_per_lvl", "mana", "mana_per_lvl", "movementspeed", "armor", "armor_per_lvl", "mr", "mr_per_lvl",
        "attackrange", "hp_regen", "hp_regen_per_lvl", "mana_regen", "mana_regen_per_lvl", "attackspeed",
        "attackspeed_ratio", "attackspeed_per_lvl", "crit_damage", "attack_windup", "windup_modifier", "missile_speed",
        "gameplay_radius", "pet_records", "missiles", "validated", "changes", "image", "splash", "icons"})

    @property
    def containers(self) -> list[ChampionAbility | ChampionPassive]:
        return [self.passive, self.q, self.w, self.e, self.r, *self.extra_abilities]

    def refresh_validated(self) -> None:
        self.validated = all(container.validated for container in self.containers)


class Champion(NewChampion):
    id: PydanticObjectId = Field(..., alias="_id")

    class Config:
        allow_population_by_field_name = True



class WikiTemplate(BaseModel):
    title: str  # "Template:Data_Veigar/Baleful_Strike"
    revision_id: int  # a newer revision on the wiki means the text changed
    text: str


class RawChampion(BaseModel):
    """Everything the loader downloaded for one champion and patch, unchanged. Never read by the user API."""
    champion_id: str
    patch: str
    build: str  # CommunityDragon's content version, "16.23.8406595+branch.releases-16-23.content.release"
    fetched_at: datetime
    cdragon: dict  # the whole <champion>.bin.json; untyped on purpose, Riot adds fields every patch
    pets: dict[str, dict] = {}  # the <character>.bin.json of every character the champion's pets name
    strings: dict[str, str] = {}  # this champion's entries from lol.stringtable.json (tooltips)
    wiki: dict[str, WikiTemplate] = {}  # per template title
    champion_data: dict = {}  # the champion's entry in the wiki's Module:ChampionData/data (cross-check, last change)



class ShortChampionPassive(BaseModel):
    name: str
    image: Image


class ShortChampion(BaseModel):
    id: PydanticObjectId = Field(..., alias="_id")
    key: str
    name: str
    champion_id: str
    positions: list[Role] = []
    classes: list[ChampionClass] = []
    range_type: RangeType  # the shop's ranged-only items (Runaan's)
    passive: ShortChampionPassive | None = None  # its tooltip's icon in the setup panel
    q: ShortChampionAbility
    w: ShortChampionAbility
    e: ShortChampionAbility
    r: ShortChampionAbility
    validated: bool
    image: Image
    splash: Image | None = None  # the setup panel's background



