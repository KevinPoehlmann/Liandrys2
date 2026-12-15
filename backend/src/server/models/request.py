from pydantic import BaseModel, Field, conint, root_validator
from src.server.models.enums import DEFAULT_DISTANCE, MAX_LEVEL, ActionType, Actor, ErrorCode
from src.server.models.result import (ActionTiming, BaseStats, BuffInterval, MainStats, ScenarioInput, SimulationWarning, StatSnapshot,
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



class DummySetup(BaseModel):
    """The Practice Tool's target dummy, raised in its steps (+100 health, +10 armor and magic resist) as bonus stats."""
    bonus_health: float = Field(0, ge=0)
    bonus_resistances: float = Field(0, ge=0)


class Setup(BaseModel):
    """One side's champion and build. Item and summoner spell positions are their slots (i3, s2), so empty slots stay null."""
    champion_id: str | None = None
    dummy: DummySetup | None = None  # instead of a champion: level 1, no ability points, items only
    level: Level  # 19 and 20 only with the top lane quest's reward
    ability_points: Rank
    items: list[str | None] = Field([], max_items=7)  # i7 only for boots, with the bot lane quest's reward
    role_quest: str | None = None  # the completed role quest's reward item (role quest slot)
    summonerspells: list[str | None] = Field([], max_items=2)
    runes: list[str] = []  # runes and stat shards
    scenario: dict[str, float | list[float]] = {}  # values of the scenario inputs that aren't chosen per cast

    @root_validator(skip_on_failure=True)
    def champion_or_dummy(cls, values: dict) -> dict:
        if (values["champion_id"] is None) == (values["dummy"] is None):
            raise ValueError("A side is either a champion (champion_id) or the target dummy (dummy)")
        if values["dummy"]:
            points = values["ability_points"]
            if values["level"] != 1 or points.q or points.w or points.e or points.r:
                raise ValueError("The target dummy is level 1 without ability points")
            if any(values["summonerspells"]) or values["runes"] or values["role_quest"]:
                raise ValueError("The target dummy takes only items")
        return values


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
    base: BaseStats
    inputs: list[ScenarioInput]


class SetupResponse(BaseModel):
    blue: SideSetup
    red: SideSetup


class ContributionRequest(V1Request):
    side: Actor  # whose items are left out, one at a time

    @root_validator(skip_on_failure=True)
    def side_is_a_champion(cls, values: dict) -> dict:
        if values["side"] != values["side"].team:
            raise ValueError("The side is 'blue' or 'red', not a pet")
        return values


class RunError(BaseModel):
    """Why one of several runs failed; the same fields as an error response's body."""
    detail: str
    code: ErrorCode
    error_id: str


class ContributionRun(BaseModel):
    effect_list: list[TickEvent] = []  # empty when the run failed
    actions: list[ActionTiming] = []  # when the combo ends, for the DPS
    health_left: dict[Actor, float] = {}  # per champion: health and shields at the fight's end, negative after a death
    error: RunError | None = None


class ItemContribution(ContributionRun):
    """The combo without one item and its actions."""
    slot: ActionType  # the item's inventory slot, i1 to i7
    item_id: str


class ContributionResponse(BaseModel):
    items: list[ItemContribution]  # in slot order, empty slots left out
    without_items: ContributionRun | None = None  # the side without any item; None when it has none
