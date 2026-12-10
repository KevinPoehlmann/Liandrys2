from pydantic import BaseModel, Field, conint
from src.server.models.enums import DEFAULT_DISTANCE, MAX_LEVEL, ActionType, Actor
from src.server.models.result import (ActionTiming, BuffInterval, MainStats, ScenarioInput, SimulationWarning, StatSnapshot,
                                      StatusInterval, TickEvent)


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
    level: Level  # 19 and 20 only with the top lane quest's reward
    ability_points: Rank
    items: list[str | None] = Field([], max_items=7)  # i7 only for boots, with the bot lane quest's reward
    role_quest: str | None = None  # the completed role quest's reward item (role quest slot)
    summonerspells: list[str | None] = Field([], max_items=2)
    runes: list[str] = []  # runes and stat shards
    scenario: dict[str, float | list[float]] = {}  # values of the scenario inputs that aren't chosen per cast


class SetupRequest(BaseModel):
    blue: Setup
    red: Setup
    allow_drafts: bool = False  # also simulate abilities that aren't validated yet (testing drafts)


class V1Request(SetupRequest):
    distance: float = Field(DEFAULT_DISTANCE, ge=0)
    combo: list[Action]


class V1Response(BaseModel):
    tick_rate: float
    damage: int
    ticks: int
    last_action_tick: int
    deaths: dict[Actor, int] = {}  # tick at which an actor's health first reached 0
    effect_list: list[TickEvent]
    warnings: list[SimulationWarning] = []
    actions: list[ActionTiming] = []
    statuses: list[StatusInterval] = []
    buffs: list[BuffInterval] = []
    stats: list[StatSnapshot] = []  # per champion in tick order; the state at a tick is the last snapshot at or before it


class SideSetup(BaseModel):
    """What the setup panel shows for one side before a combo runs."""
    stats: MainStats  # once the fight's start rules ran
    inputs: list[ScenarioInput]


class SetupResponse(BaseModel):
    blue: SideSetup
    red: SideSetup

