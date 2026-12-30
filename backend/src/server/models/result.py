from pydantic import BaseModel

from src.server.models.enums import (ActionType, Actor, CostResource, DamageSubType, DamageType, EffectType, OriginKind,
                                     StatusType)


class Origin(BaseModel):
    """Where a result comes from, for the damage breakdown: champion parts by slot, everything else by name."""
    kind: OriginKind
    name: str  # "Q", "passive", "BA", "Ignite", "Sheen", "health"
    buff: str | None = None  # "hemorrhage", "tibbers_aura"

    class Config:
        frozen = True  # hashable, so results can be grouped by origin


class EffectResult(BaseModel):
    source: ActionType
    actor: Actor
    target: Actor
    type_: EffectType
    value: float
    raw: float = 0
    mitigated: float = 0
    overheal: float = 0
    damage_sub_type: DamageSubType | None = None
    resource: CostResource | None = None  # for costs and regeneration
    origin: Origin | None = None
    dmg_tags: list[DamageType] = []  # for damage: all its tags (Conqueror and Electrocute filter by them)
    cast: int | None = None  # the cast instance (attack, cast, item active) it belongs to


class SimulationWarning(BaseModel):
    """Something in the build that the result can't be trusted for, e.g. a rune that isn't validated yet."""
    actor: Actor
    origin: Origin
    message: str


class TickEvent(BaseModel):
    tick: int
    result: list[EffectResult]


class ActionTiming(BaseModel):
    """A combo action as it ran, in ticks, for the timeline. A cancelled attack starts over as its own entry."""
    index: int | None  # its position in the request's combo
    actor: Actor
    action_type: ActionType  # the slot that ran, after swaps (Aphelios' weapons)
    stage: int = 0  # the index of the ability stage that ran; above 0 it was a recast
    cast: int  # the cast instance, as in EffectResult.cast
    earliest: int  # when its delay let it start; a later start waited for a cooldown, CC, resource or stage condition
    start: int
    end: int  # the end of its cast time or windup
    channel_end: int | None = None
    dash_end: int | None = None
    cooldown_ready: int | None = None  # the slot's ready tick before its next cast or at the fight's end; None: never
    interrupted: bool = False  # a CC cancelled the windup, broke the channel or stopped the dash


class StatusInterval(BaseModel):
    """A status (CC, slow, grievous wounds, ...) on a unit, with its duration after tenacity."""
    bearer: Actor
    type_: StatusType
    start: int
    end: int | None  # cut short by a cleanse; None: no end
    strength: float = 0
    source: Actor
    origin: Origin | None = None


class BuffInterval(BaseModel):
    """A buff from the tick it appeared to the tick it was gone; a refresh extends it, a new instance is a new interval."""
    bearer: Actor
    name: str
    source: Actor
    origin: Origin
    start: int
    end: int | None  # None: still active at the fight's end
    stacks: list[tuple[int, int]]  # (tick, stack count) whenever the count changed


class MainStats(BaseModel):
    """The stats the setup panel shows; percentages as fractions (0.25 = 25 %)."""
    hp: float
    hp_regen: float  # per second
    resource: CostResource  # what the abilities cost; mana and energy share the mana stats
    resource_max: float
    resource_regen: float  # per second
    ad: float
    ap: float
    armor: float
    mr: float
    attack_speed: float  # attacks per second
    bonus_attack_speed: float  # what scales with the champion's ratio, as formulas' bonus_attackspeed
    ability_haste: float
    crit_chance: float
    move_speed: float
    heal_and_shield_power: float
    lethality: float
    armor_pen_percent: float
    magic_pen: float
    magic_pen_percent: float
    life_steal: float
    omnivamp: float
    attack_range: float
    tenacity: float


class BaseStats(BaseModel):
    """A champion's own values at its level; bonus = total - base, as the formulas' bonus_<stat> read it."""
    hp: float
    hp_regen: float
    resource_max: float
    resource_regen: float
    ad: float
    armor: float
    mr: float
    attack_speed: float
    move_speed: float
    attack_range: float


class StatSnapshot(BaseModel):
    """A champion's state from `tick` until its next snapshot; one is taken only when something changed."""
    actor: Actor
    tick: int
    current_hp: float
    current_resource: float
    shield: float  # all active shields together
    stats: MainStats


class ScenarioInput(BaseModel):
    """A declared scenario input with its bounds evaluated for this build, for the UI's controls."""
    name: str
    slot: ActionType  # where a per-cast input's value goes: the combo action of this slot, in `params`
    origin: Origin
    description: str = ""
    default: float | list[float]
    min: float | None = None
    max: float | None = None
    per_cast: bool = False
    many: bool = False
    choices: list[str] = []
