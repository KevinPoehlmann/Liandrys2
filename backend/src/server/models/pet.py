import re

from pydantic import BaseModel, Field, validator

from src.server.models.enums import DamageSubType, DamageType, Stat
from src.server.models.passive import Passive
from src.server.models.rule import Formula, StrictModel


# The name becomes part of the actor id, e.g. 'blue.tibbers'.
PET_NAME = re.compile(r"[a-z][a-z0-9_]*")
CHARACTER_NAME = re.compile(r"[a-z][a-z0-9]*")


class PetRecord(BaseModel):
    """A pet's base stats from its own CommunityDragon character (`annietibbers`), in the champion stats' units.

    Often placeholders where the summoning ability calculates the real value (Tibbers' health): a pet's stat formula wins.
    """
    hp: float
    hp_per_lvl: float
    ad: float
    ad_per_lvl: float
    armor: float
    armor_per_lvl: float
    mr: float
    mr_per_lvl: float
    movementspeed: float
    attackrange: float
    attackspeed: float
    attack_windup: float
    missile_speed: float


class PetAttack(StrictModel):
    amount: Formula
    dmg_type: list[DamageType] = [DamageType.BASIC]
    dmg_sub_type: DamageSubType = DamageSubType.PHYSIC
    # Both come from the pet's record unless entered here.
    windup: float | None = Field(None, gt=0, lt=1)  # share of the attack time, like a champion's attack_windup
    windup_max: float | None = Field(None, gt=0)  # seconds; a slow attack's windup stops growing here (Tibbers 0.4, measured)
    missile_speed: float | None = None
    can_crit: bool = False  # with the owner's crit chance and damage (Aphelios' Sentry; Yorick's ghouls and Maiden don't)
    first_attack_delay: Formula = "0"  # seconds from the summon to the first attack


class Pet(StrictModel):
    """A unit summoned by an ability. It attacks its owner's enemy on its own until it expires.

    Stat formulas use the rank of the summoning ability and read the owner with `owner_`, e.g. `owner_ap`. A stat
    without a formula comes from the record of `character`, which the loader fetches on its next run.

    By default everything scales live. `snapshot` fixes single stats at the summon (Yorick's ghouls keep their max
    health), `snapshot_owner` fixes the owner's stats and level for every formula of the pet (Tibbers' health and damage).
    """
    name: str
    character: str | None = None  # CommunityDragon's character folder, e.g. 'annietibbers'
    duration: Formula
    stats: dict[Stat, Formula] = {}
    snapshot: list[Stat] = []
    snapshot_owner: bool = False
    attack: PetAttack
    passive: Passive = Passive(name="")

    @validator("name")
    def name_fits_actor_id(cls, name: str) -> str:
        if not PET_NAME.fullmatch(name):
            raise ValueError(f"Pet name '{name}' must be lowercase letters, digits and '_', e.g. 'tibbers'")
        return name

    @validator("character")
    def character_is_a_folder_name(cls, character: str | None) -> str | None:
        if character is not None and not CHARACTER_NAME.fullmatch(character):
            raise ValueError(f"Character '{character}' must be CommunityDragon's folder name: lowercase letters and digits")
        return character
