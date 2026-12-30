from dataclasses import dataclass, field

from src.server.models.enums import ActionType, Actor
from src.server.models.rule import Rule


@dataclass
class RuleEvent:
    """The actions of one rule, landing together on a tick."""
    rule: Rule
    slot: ActionType
    owner: Actor
    target: Actor
    bearer: Actor | None = None
    buff: str | None = None
    crit: bool | None = None  # an attack's crit choice, shared by its on-attack and on-hit rules
    attack: bool = False  # an attack's hit or one of its on-attack/on-hit rules: the formula variable `crit` reads `crit`
    cast: int | None = None  # the cast instance; everything that follows from a cast shares it (on-hit, DoT ticks)
    damage_factor: float = 1  # on-hit and on-attack rules of an Attack action (Purge: 0.5)
    values: dict[str, float] = field(default_factory=dict)  # `damage`/`health_damage` in damage-triggered rules
    # An attack whose damage a buff replaces: its formulas read that buff's container, its crits that crit multiplier.
    formula_slot: ActionType | None = None
    crit_damage: str | None = None
    blockable: bool = False  # the hit of a blockable rule's Attack: a spell shield blocks it when it lands


@dataclass
class AttackLaunch:
    """An attack's windup is over: blind decides now whether its hit misses (on-attack fires at the same tick)."""
    hit: RuleEvent


@dataclass
class BuffTick:
    bearer: Actor
    buff: str
    tick: int


@dataclass
class PetAttackDue:
    """The pet attacks as soon as it can, starting at this tick."""
    pet: Actor


@dataclass
class PetExpire:
    pet: Actor


@dataclass
class BuffEnd:
    bearer: Actor
    buff: str
    end: int


@dataclass
class DashEnd:
    """The owner arrives: the stage's `on_dash_end` rules run. Airborne takes it out of the queue (Poppy W would too)."""
    owner: Actor
    target: Actor
    slot: ActionType
    start: int
    end: int
    rule_events: list[RuleEvent] = field(default_factory=list)
    cast: int | None = None


@dataclass
class ChannelEnd:
    """The channel is over: the stage's rules land. A CC that breaks it takes it out of the queue, or runs it at once."""
    owner: Actor
    target: Actor
    slot: ActionType
    start: int
    end: int
    duration: float  # seconds, what `channeled` reads when it isn't broken
    release: bool
    exceptions: set[ActionType]  # slots usable meanwhile
    rule_events: list[RuleEvent] = field(default_factory=list)
    interrupt_events: list[RuleEvent] = field(default_factory=list)
    cooldown_from_end: bool = False  # the cooldown counts from the channel's end, so a break moves it forward
    cast: int | None = None


@dataclass
class ActionEffect:
    """What an action returns: the tick its cast time ends and the rule events it starts."""
    tick: int
    rule_events: list[RuleEvent] = field(default_factory=list)
    windup_cancel: set = field(default_factory=set)
    dash: DashEnd | None = None
    channel: ChannelEnd | None = None
    stage: int = 0  # the index of the ability stage that ran
    buff_ends: list[str] = field(default_factory=list)  # the caster's buffs whose end the action moved (single_use)
