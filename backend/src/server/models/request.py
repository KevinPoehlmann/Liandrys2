from pydantic import BaseModel, Field, conint
from src.server.models.enums import DEFAULT_DISTANCE, MAX_LEVEL, ActionType, Actor
from src.server.models.result import SimulationWarning, TickEvent


Level = conint(ge=1, le=MAX_LEVEL)


class Rank(BaseModel):
    q: conint(ge=0)
    w: conint(ge=0)
    e: conint(ge=0)
    r: conint(ge=0)


class Action(BaseModel):
    actor: Actor
    target: Actor
    action_type: ActionType
    outcome: str | None = None
    crit: bool | None = None  # for attacks: True/False picks it, None uses the expected value
    # Seconds to wait after the end of the actor's own previous action before this one may start (Urgot's Purge); the
    # first action of a champion waits from the fight's start. Each champion's actions run in their order, both at once.
    delay: float = Field(0, ge=0)
    params: dict[str, float] = {}  # values of the ability's per-cast inputs (Bushwhack's step-in time)



class Setup(BaseModel):
    """One side's champion and build. Item and summoner spell positions are their slots (i3, s2), so empty slots stay null."""
    champion_id: str
    level: Level
    ability_points: Rank
    items: list[str | None] = Field([], max_items=6)
    summonerspells: list[str | None] = Field([], max_items=2)
    runes: list[str] = []  # runes and stat shards


class V1Request(BaseModel):
    blue: Setup
    red: Setup
    distance: float = Field(DEFAULT_DISTANCE, ge=0)
    allow_drafts: bool = False  # also simulate abilities that aren't validated yet (testing drafts)
    combo: list[Action]


class V1Response(BaseModel):
    tick_rate: float
    damage: int
    ticks: int
    last_action_tick: int
    deaths: dict[Actor, int] = {}  # tick at which an actor's health first reached 0
    effect_list: list[TickEvent]
    warnings: list[SimulationWarning] = []


class ItemRequest(BaseModel):
    items: list[str]
    new_item: str

