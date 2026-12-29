from typing import Annotated, Literal, Union

from pydantic import BaseModel, Extra, Field, validator
from pydantic.validators import str_validator

from src.server.models.enums import (
    ActionType,
    Comparison,
    CostResource,
    DamageSubType,
    DamageType,
    RangeType,
    RuleActionType,
    Stat,
    StatMode,
    StatusType,
    Target,
    Trigger
)


class StrictModel(BaseModel):
    class Config:
        extra = Extra.forbid


class _MarkedString(str):
    """A plain `str` whose JSON schema carries a `format`, so the editor can pick a widget. The validator returns the
    plain string, so stored data and comparisons don't change."""
    FORMAT = ""

    @classmethod
    def __get_validators__(cls):
        yield str_validator

    @classmethod
    def __modify_schema__(cls, schema: dict) -> None:
        schema["format"] = cls.FORMAT


class Formula(_MarkedString):
    """Evaluated by `simulation/formula.py`."""
    FORMAT = "formula"


class BuffName(_MarkedString):
    """The name of a buff defined in the same document."""
    FORMAT = "buff"


class MissileName(_MarkedString):
    """A key of the champion's `missiles` (its CDragon missile objects, kept by the loader)."""
    FORMAT = "missile"


class IconKey(_MarkedString):
    """A key of the champion's `icons` (its HUD folder's icons, kept by the loader)."""
    FORMAT = "icon"


class SpellName(_MarkedString):
    """A CDragon spell of the same champion (`mScriptName`)."""
    FORMAT = "spell"


class DamageProps(StrictModel):
    target: Target
    amount: Formula
    dmg_type: list[DamageType] = [DamageType.ABILITY]
    dmg_sub_type: DamageSubType = DamageSubType.PHYSIC
    vamp: float = 0.0
    can_crit: bool = False  # crits with the attack it belongs to (Crippling Strike yes, Tumble no)
    # Set off by a hit, but no on-hit damage: full even from a Purge shot, which halves on-hits (Echoing Flames).
    ignores_on_hit_factor: bool = False

class ExecuteProps(StrictModel):
    target: Target

class ToggleBuffProps(StrictModel):
    """Applies the buff, or removes it if it is active (Nidalee's form swap)."""
    buff: BuffName
    target: Target

class AttackProps(StrictModel):
    """An attack an ability makes on its own (Urgot's Purge): its own cast instance, on-attack and on-hit effects, basic damage."""
    target: Target
    amount: Formula
    can_crit: bool = False
    on_hit_factor: Formula = "1"  # on-hit and on-attack damage of this attack (Purge: 50 %)
    attack_speed: Formula | None = None  # sets the windup; None = the champion's attack speed (Purge: fixed 3.0)
    on_attack: bool = True  # False: fires no on-attack effects, on-hit still applies (Aphelios R, Onslaught)

class HealProps(StrictModel):
    target: Target
    amount: Formula

class ShieldProps(StrictModel):
    target: Target
    amount: Formula
    duration: Formula
    dmg_sub_type: DamageSubType = DamageSubType.TRUE
    # Adds onto the target's active shield from the same slot and actor, with the new duration (Lux W's return).
    stack: bool = False
    max: Formula | None = None  # caps the shield, a stacked one in total (Severum's overheal)

class StatusProps(StrictModel):
    target: Target
    status: StatusType
    duration: Formula
    strength: Formula = "0"

class ApplyBuffProps(StrictModel):
    buff: BuffName
    target: Target
    stacks: Formula = "1"
    duration: Formula | None = None  # replaces the buff's duration for this application (Sylas' passive refresh to 1 s)

class RemoveBuffProps(StrictModel):
    buff: BuffName
    target: Target
    stacks: Formula | None = None  # None removes the whole buff

class ResetAttackProps(StrictModel):
    pass

class ModifyCooldownProps(StrictModel):
    slot: ActionType | None = None  # None: the rule's own ability (Pounce)
    amount: Formula = "0"  # seconds off the remaining cooldown
    reset: bool = False
    at_most: Formula | None = None  # the remaining cooldown becomes at most this (Pounce on a Hunted target)

class SummonProps(StrictModel):
    pet: str

class PayCostProps(StrictModel):
    resource: CostResource
    amount: Formula

class CleanseProps(StrictModel):
    """Removes the listed status types and every buff with one of the tags (Cleanse, QSS and Mikael's differ in both)."""
    target: Target
    statuses: list[StatusType] = []
    buff_tags: list[str] = []

class LockProps(StrictModel):
    """The owner can't attack or cast for `duration` seconds, except the listed slots (Sanguine Pool: summoners, items)."""
    duration: Formula
    exceptions: list[ActionType] = []

class CustomProps(StrictModel):
    function: str
    args: dict[str, str] = {}


class DamageAction(StrictModel):
    type_: Literal[RuleActionType.DAMAGE]
    props: DamageProps

class HealAction(StrictModel):
    type_: Literal[RuleActionType.HEAL]
    props: HealProps

class ShieldAction(StrictModel):
    type_: Literal[RuleActionType.SHIELD]
    props: ShieldProps

class StatusAction(StrictModel):
    type_: Literal[RuleActionType.STATUS]
    props: StatusProps

class ApplyBuffAction(StrictModel):
    type_: Literal[RuleActionType.APPLY_BUFF]
    props: ApplyBuffProps

class RemoveBuffAction(StrictModel):
    type_: Literal[RuleActionType.REMOVE_BUFF]
    props: RemoveBuffProps

class ResetAttackAction(StrictModel):
    type_: Literal[RuleActionType.RESET_ATTACK]
    props: ResetAttackProps = ResetAttackProps()

class ModifyCooldownAction(StrictModel):
    type_: Literal[RuleActionType.MODIFY_COOLDOWN]
    props: ModifyCooldownProps

class SummonAction(StrictModel):
    type_: Literal[RuleActionType.SUMMON]
    props: SummonProps

class PayCostAction(StrictModel):
    type_: Literal[RuleActionType.PAY_COST]
    props: PayCostProps

class CleanseAction(StrictModel):
    type_: Literal[RuleActionType.CLEANSE]
    props: CleanseProps

class LockAction(StrictModel):
    type_: Literal[RuleActionType.LOCK]
    props: LockProps

class ExecuteAction(StrictModel):
    type_: Literal[RuleActionType.EXECUTE]
    props: ExecuteProps

class AttackAction(StrictModel):
    type_: Literal[RuleActionType.ATTACK]
    props: AttackProps

class ToggleBuffAction(StrictModel):
    type_: Literal[RuleActionType.TOGGLE_BUFF]
    props: ToggleBuffProps

class CustomAction(StrictModel):
    type_: Literal[RuleActionType.CUSTOM]
    props: CustomProps


# The discriminator picks the action class by `type_`, so nested parsing needs no custom parse_obj.
RuleAction = Annotated[
    Union[
        DamageAction, HealAction, ShieldAction, StatusAction, ApplyBuffAction,
        RemoveBuffAction, ResetAttackAction, ModifyCooldownAction, SummonAction, PayCostAction, LockAction, CleanseAction, ExecuteAction, AttackAction, ToggleBuffAction, CustomAction
    ],
    Field(discriminator="type_")
]


class TriggerFilter(StrictModel):
    source: list[ActionType] | None = None


class Condition(StrictModel):
    actor: Target
    key: Formula
    comparison: Comparison
    value: Formula


class ReturnFlight(StrictModel):
    """A missile that turns around and hits again on its way back (Ahri Q): the rule lands when the return hits."""
    missile: MissileName  # the returning missile, flying from the turning point
    turn_at: Formula  # units from the caster's center; the outgoing missile object's range is often not it (Ahri Q 900, not 1000)


class Rule(StrictModel):
    trigger: Trigger | None = None
    filter: TriggerFilter | None = None
    outcome: str | None = None
    conditions: list[Condition] = []
    actions: list[RuleAction] = []
    delay: Formula = "0"
    # A stage rule's delay counts from the cast start, not its end: effects before the lock ends (Lux W's first shield).
    from_cast_start: bool = False
    # The flight comes from the champion's missile; the formulas below are for the rest (items, runes, measurements).
    missile: MissileName | None = None
    speed: Formula = "0"  # missile start speed, 0 without acceleration = instant
    acceleration: Formula = "0"  # negative: slows down to min_speed
    min_speed: Formula = "0"
    max_speed: Formula = "0"  # 0 = no cap
    returning: ReturnFlight | None = None  # needs `missile`, the outgoing one, which flies all the way to the turn
    # Seconds before the same cast instance can trigger this rule again on the same target; "inf" = once (Electrocute).
    cast_cooldown: Formula | None = None
    for_each: str | None = None  # a `many` input: the rule runs once per value, which formulas read as `each`
    # None: as its container says, except DoT ticks. Set it where the wiki differs: Zed R's mark pop isn't blocked.
    blocked_by_spell_shield: bool | None = None
    # Skipped entirely, the owner's part too, once a spell shield blocked this cast on the target (Sylas E2's pull).
    cancelled_by_block: bool = False

    @validator("from_cast_start")
    def cast_start_only_for_stage_rules(cls, from_cast_start: bool, values: dict) -> bool:
        if from_cast_start and values.get("trigger") is not None:
            raise ValueError("'from_cast_start' only works on a stage's plain rules (no trigger)")
        return from_cast_start

    @validator("returning")
    def returning_needs_outgoing_missile(cls, returning: ReturnFlight | None, values: dict) -> ReturnFlight | None:
        if returning is not None and values.get("missile") is None:
            raise ValueError("'returning' needs the outgoing 'missile'")
        return returning


class StatModifier(StrictModel):
    stat: Stat
    formula: Formula
    mode: StatMode = StatMode.FLAT
    conversion: bool = False
    snapshot: bool = False  # on a buff: evaluated once when the buff is applied (Riven R's bonus AD)


class SlowedWhile(StrictModel):
    """While `buff` is on the bearer, this buff's time runs at `rate` (Crimson Rush drains 75% slower in Sanguine Pool)."""
    buff: BuffName
    rate: float = Field(..., gt=0, lt=1)


class AttackDamage(StrictModel):
    """Replaces a basic attack's damage while its buff is active (Sylas' Petricite Burst); still basic damage."""
    amount: Formula
    dmg_type: list[DamageType] = [DamageType.BASIC]  # more tags: Takedown's attack is also ability damage
    dmg_sub_type: DamageSubType = DamageSubType.PHYSIC
    can_crit: bool = True
    crit_damage: Formula | None = None  # the crit multiplier; None = the attacker's crit damage

    @validator("dmg_type")
    def stays_basic_damage(cls, dmg_type: list[DamageType]) -> list[DamageType]:
        # The basic tag is what applies on-hit effects (Simulation's on-hit step).
        if DamageType.BASIC not in dmg_type:
            raise ValueError(f"'dmg_type' must keep '{DamageType.BASIC.value}': the attack stays basic damage")
        return dmg_type


class Buff(StrictModel):
    name: str
    duration: Formula = "inf"  # seconds; "inf" = until removed, like every duration
    max_stacks: int = Field(1, ge=0)  # 0 = unlimited (Veigar's Phenomenal Evil)
    refresh: bool = True
    # Seconds per further stack once the duration ends (whole buff updates); one stack falls off at a time (Rev'd up).
    stack_decay: Formula | None = None
    interval: Formula = "0"
    tick_on_apply: bool = False
    tick_on_end: bool = False
    # Slots that may start during the windup of an attack made while this buff is active; the hit still lands.
    windup_cancel: list[ActionType] = []
    # CC can't cancel the windup of an attack made while this buff is active, only polymorph can (Kalista, Jhin's 4th shot).
    uncancellable_windup: bool = False
    slowed_while: list[SlowedWhile] = []
    tags: list[str] = []  # e.g. "summoner_debuff", for Cleanse
    blocks: list[ActionType] = []  # slots its bearer can't use while it is active; they wait (no attacks during Purge)
    replaces: dict[ActionType, str] = {}  # slot -> key of an extra ability its bearer uses instead (cougar form)
    # The replacing abilities are used once (Hijack's stolen ult): the buff ends with their last stage or when their
    # recast window closes, and every key it replaced restarts its own cooldown then, also when the buff runs out.
    single_use: bool = False
    range_type: RangeType | None = None  # overrides melee/ranged while active (cougar form is melee)
    attack_missile: MissileName | None = None  # ranged attacks fly this missile while active (Jinx' rockets, Aphelios' guns)
    attack_damage: AttackDamage | None = None  # chosen when the attack starts, like the missile
    spell_shield: bool = False  # blocks the next hostile ability, then ends (Sivir E, Banshee's Veil)
    # Flat reduction after resistances, once per incoming cast instance, one stack each (Bone Plating).
    damage_block: Formula | None = None
    # The damage block works only against the counterpart of the rule that applied it (Bone Plating: the champion
    # whose damage triggered it); False = against everyone.
    against_trigger: bool = False
    stats: list[StatModifier] = []
    rules: list[Rule] = []

    @validator("name")
    def name_is_identifier(cls, name: str) -> str:
        # Formulas read stacks as `stacks_<name>`, so the name must be a valid Python identifier.
        if not name.isidentifier():
            raise ValueError(f"Buff name '{name}' must be a valid identifier, e.g. 'silver_bolts'")
        return name


class Input(StrictModel):
    """A value the user chooses for the scenario, e.g. Annie's Pyromania stacks at the start."""
    name: str
    default: float | list[float] = 0
    min: Formula | None = None  # evaluated like the container's formulas, so a bound can be a named value
    max: Formula | None = None
    description: str = ""
    per_cast: bool = False  # chosen per cast in Action.params (Riven Q cancel, Tides of Blood charge); the default otherwise
    many: bool = False  # a list of values, used by Rule.for_each (traps placed before the fight)
    # Names for the values 0, 1, 2, ... (the starting form "Human", "Cougar"); the value is the chosen index.
    choices: list[str] = []

    @validator("name")
    def name_is_identifier(cls, name: str) -> str:
        # Formulas read the input by its name.
        if not name.isidentifier():
            raise ValueError(f"Input name '{name}' must be a valid identifier, e.g. 'pyromania_start'")
        return name

    @validator("choices")
    def choices_are_the_bounds(cls, choices: list[str], values: dict) -> list[str]:
        if not choices:
            return choices
        if len(choices) < 2:
            raise ValueError("An input with choices needs at least two")
        if values.get("min") is not None or values.get("max") is not None:
            raise ValueError("An input with choices takes no min or max, its values are the choices' indices")
        default = values.get("default", 0)
        if not all(is_choice(value, choices) for value in (default if isinstance(default, list) else [default])):
            raise ValueError(f"The default {default} is no index of the choices (0 to {len(choices) - 1})")
        return choices


def is_choice(value: float, choices: list[str]) -> bool:
    return value in range(len(choices))


class Dash(StrictModel):
    """Starts when the cast time ends and lasts distance / speed; the owner can't attack or cast meanwhile."""
    distance: Formula  # units
    speed: Formula  # units per second
    exceptions: list[ActionType] = []  # slots usable during the dash (Vayne: R during Tumble)


class Channel(StrictModel):
    """Starts when the cast time ends, like the stage's rules; its `on_channel_end` rules land at its end. A CC that
    stops casting breaks it (stun, silence, airborne, ...), but not during the cast time: `on_channel_interrupt` rules
    run, the cast's pending rules are cancelled. Their formulas read the seconds it lasted as `channeled`."""
    duration: Formula  # seconds
    # A break releases the channel early instead: the `on_channel_end` rules land at once (Tides of Blood's charge).
    release: bool = False
    exceptions: list[ActionType] = []  # slots usable during the channel


class Stage(StrictModel):
    recast_window: Formula = "0"  # seconds after the previous stage's cast to cast this one, else the ability starts over
    recast_delay: Formula = "0"  # earliest seconds after the previous stage's cast (Riven Q: 0.3125)
    cast_time: Formula | None = None  # None: the ability's; recasts often differ (Akali E 0.1, Annie R none)
    counts_as_cast: bool | None = None  # None: the ability's; Lux E's detonation doesn't proc Sheen
    usable_during_casts: bool = False  # may start during another ability's cast time or a windup (Lux E's detonation)
    icon: IconKey | None = None  # a key of Champion.icons (Sion's W recast: "sion_w2"); None shows the ability's image
    # The stage can only start while all hold; the combo waits for them (Gravitum Q needs a Gravitum-slowed target).
    conditions: list[Condition] = []
    outcomes: list[str] = []
    dash: Dash | None = None
    channel: Channel | None = None
    rules: list[Rule] = []

    @validator("channel")
    def dash_or_channel(cls, channel: Channel | None, values: dict) -> Channel | None:
        if channel is not None and values.get("dash") is not None:
            raise ValueError("A stage can't both dash and channel yet")
        return channel

    @validator("conditions", each_item=True)
    def no_bearer_before_the_cast(cls, condition: Condition) -> Condition:
        if condition.actor == Target.BEARER:
            raise ValueError("A stage condition can't read 'bearer': only buff rules have one, use 'self' or 'target'")
        return condition

    @validator("rules")
    def outcomes_are_declared(cls, rules: list[Rule], values: dict) -> list[Rule]:
        declared = values.get("outcomes", [])
        for rule in rules:
            if rule.outcome is not None and rule.outcome not in declared:
                raise ValueError(f"Outcome '{rule.outcome}' is not one of the stage's outcomes {declared}")
        return rules

    @validator("rules")
    def arrival_needs_a_dash(cls, rules: list[Rule], values: dict) -> list[Rule]:
        if values.get("dash") is None and any(rule.trigger == Trigger.ON_DASH_END for rule in rules):
            raise ValueError("A rule with trigger 'on_dash_end' needs a stage with a dash")
        return rules

    @validator("rules")
    def interrupt_needs_a_channel(cls, rules: list[Rule], values: dict) -> list[Rule]:
        for trigger in (Trigger.ON_CHANNEL_END, Trigger.ON_CHANNEL_INTERRUPT):
            if values.get("channel") is None and any(rule.trigger == trigger for rule in rules):
                raise ValueError(f"A rule with trigger '{trigger.value}' needs a stage with a channel")
        return rules
