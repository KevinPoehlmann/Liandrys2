from pathlib import Path
from pydantic import BaseModel, Field, validator, ValidationError

from src.server.models.image import Image




class ChampionsJson(BaseModel):
    typ: str = Field(..., alias="type")
    frmt: str = Field(..., alias="format")
    version: str
    data: dict


class StatsJson(BaseModel):
    hp: float
    hpperlevel: float
    mp: float
    mpperlevel: float
    movespeed: float
    armor: float
    armorperlevel: float
    spellblock: float
    spellblockperlevel: float
    attackrange: float
    hpregen: float
    hpregenperlevel: float
    mpregen: float
    mpregenperlevel: float
    crit: float
    critperlevel: float
    attackdamage: float
    attackdamageperlevel: float
    attackspeedperlevel: float
    attackspeed: float


class SpellJson(BaseModel):
    id_: str = Field(..., alias="id")
    name: str
    description: str
    tooltip: str
    leveltip: dict = {}
    maxrank: int
    cooldown: list[float]
    cooldownBurn: str
    cost: list[int]
    costBurn: str
    datavalues: dict
    effect: list
    effectBurn: list
    vars: list
    costType: str
    maxammo: str
    range_: list[int] = Field(..., alias="range")
    rangeBurn: str
    image: Image
    resource: str = ""


class PassiveJson(BaseModel):
    name: str
    description: str
    image: Image


class ChampionJson(BaseModel):
    id_: str = Field(..., alias="id")
    key: str
    name: str
    title: str
    image: Image
    skins: list[dict]
    lore: str
    blurb: str
    allytips: list[str]
    enemytips: list[str]
    tags: list[str]
    partype: str
    info: dict
    stats: StatsJson
    spells: list[SpellJson]
    passive: PassiveJson
    recommended: list




class ItemsJson(BaseModel):
    typ: str = Field(..., alias="type")
    version: str
    basic: dict
    data: dict
    groups: list[dict]
    tree: list[dict]


class GoldJson(BaseModel):
    base: int
    purchasable: bool
    total: int
    sell: int


class ItemJson(BaseModel):
    name: str
    description: str
    colloq: str
    plaintext: str
    from_: list[str] = Field(alias="from", default=[])
    into: list[str] = []
    image: Image
    gold: GoldJson
    tags: list[str]
    maps: dict
    stats: dict

    class Config:
        allow_population_by_field_name = True



class RuneJson(BaseModel):
    id_: int = Field(..., alias="id")
    key: str
    icon: str
    name: str
    shortDesc: str
    longDesc: str


class RuneRowJson(BaseModel):
    runes: list[RuneJson]


class RuneTreeJson(BaseModel):
    id_: int = Field(..., alias="id")
    key: str
    icon: str
    name: str
    slots: list[RuneRowJson]



class SummonerspellsJson(BaseModel):
    typ: str = Field(..., alias="type")
    version: str
    data: dict


class SummonerspellJson(BaseModel):
    id_: str = Field(..., alias="id")
    name: str
    description: str
    tooltip: str
    maxrank: int
    cooldown: list[int]
    cooldownBurn: str
    cost: list[int]
    costBurn: str
    datavalues: dict
    effect: list
    effectBurn: list
    vars: list
    key: str
    summonerLevel: int
    modes: list[str]
    costType: str
    maxammo: str
    range_: list[int] = Field(..., alias="range")
    rangeBurn: str
    image: Image
    resource: str




#--------------------------------------------------------------------------

class InfoJson(BaseModel):
    wikiNames: dict[str, dict[str, str]]  # type ⇒ Data Dragon id ⇒ wiki page, only where the automatic lookup fails
