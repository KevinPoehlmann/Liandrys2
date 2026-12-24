from dataclasses import replace
import math

from src.server.models.enums import ActionType, AdaptiveType, CostResource, DamageSubType, RuleActionType, Stat, Target, UnitKind
from src.server.models.result import Origin
from src.server.models.missile import Missile
from src.server.models.pet import Pet, PetRecord
from src.server.models.rule import DamageAction, DamageProps, Rule
from src.server.simulation.character import Character, clamp_attackspeed
from src.server.simulation.exceptions import DataError
from src.server.simulation.formula import FormulaContext, evaluate_formula


class OwnerSnapshot:
    """The owner as a pet with `snapshot_owner` sees them: stats and level from the summon, the rest live.

    Buff stacks, ranks and cooldowns stay live: League snapshots stats, not the owner's state.
    """

    def __init__(self, owner: Character) -> None:
        self._owner = owner
        self.level: int = owner.level
        self.kind: UnitKind = owner.kind
        self.is_ranged: bool = owner.is_ranged
        self._stats = {stat: owner.get_stat(stat) for stat in Stat}
        self._base_stats = {stat: owner.get_base_stat(stat) for stat in Stat}

    @property
    def current_hp(self) -> float:
        return self._owner.current_hp

    @property
    def hp_before_hit(self) -> float:
        return self._owner.hp_before_hit

    def get_stat(self, stat: Stat) -> float:
        return self._stats[stat]

    def get_base_stat(self, stat: Stat) -> float:
        return self._base_stats[stat]

    def get_points(self, slot: ActionType) -> int:
        return self._owner.get_points(slot)

    def get_buff_stacks(self, buff: str) -> int:
        return self._owner.get_buff_stacks(buff)

    def get_buff_elapsed(self, buff: str) -> float:
        return self._owner.get_buff_elapsed(buff)

    def get_buff_remaining(self, buff: str) -> float:
        return self._owner.get_buff_remaining(buff)

    def get_cooldown(self, slot: ActionType) -> float:
        return self._owner.get_cooldown(slot)

    def get_cooldown_multiplier(self, slot: ActionType) -> float:
        return self._owner.get_cooldown_multiplier(slot)


class PetCharacter(Character):
    """A summoned unit: stats come from formulas, it has a passive and a basic attack but no abilities."""
    kind: UnitKind = UnitKind.PET
    require_validated: bool = False  # its passive belongs to the summoning ability, which was checked when cast

    @property
    def is_ranged(self) -> bool:
        return self.attack_missile_speed() > 0

    def missile(self, name: str) -> Missile:
        return self.owner.missile(name)  # a pet's rules fly the owner's missiles (the pet has no spell objects)

    def attack_missile_speed(self) -> float:
        speed = self.definition.attack.missile_speed
        if speed is None:
            speed = self.record.missile_speed if self.record else 0
        return speed

    def __init__(self, definition: Pet, owner: Character, slot: ActionType) -> None:
        self.definition: Pet = definition
        self.owner: Character = owner
        self.summon_slot: ActionType = slot
        self.name: str = definition.name
        self.passive = definition.passive
        self.expired: bool = False
        self.end: int | float = math.inf  # its expire tick; rules on it still run, new attacks don't start
        self.attack_due: int | None = None  # the tick of its next PetAttackDue; older ones are stale
        self.extra_slots: dict = {}
        self.record: PetRecord | None = owner.champion.pet_records.get(definition.character or "")
        self.owner_view: Character | OwnerSnapshot = OwnerSnapshot(owner) if definition.snapshot_owner else owner
        self.stat_snapshots: dict[Stat, float] = {}
        self._setup(owner.level, {}, {}, {})
        self.stat_snapshots = {stat: self.get_base_stat(stat) for stat in definition.snapshot}
        self.recording_stats = False  # the stat timeline covers the champions only, for now


    def _casting_resource(self) -> CostResource:
        return CostResource.NONE

    def _scenario(self, given: dict[str, float]) -> dict[str, float]:
        return self.owner.scenario  # the owner declares its pets' inputs, the combo sets them for the owner

    # A pet has no abilities: ranks and cooldowns in its formulas are its owner's (`rank_r` is Annie's R rank).
    def get_rank(self, slot: ActionType) -> int:
        return self.owner.get_rank(slot)

    def get_points(self, slot: ActionType) -> int:
        return self.owner.get_points(slot)

    def get_max_rank(self, slot: ActionType) -> int:
        return self.owner.get_max_rank(slot)

    def get_cooldown(self, slot: ActionType) -> float:
        return self.owner.get_cooldown(slot)

    def get_cooldown_multiplier(self, slot: ActionType) -> float:
        return self.owner.get_cooldown_multiplier(slot)

    def origin(self, slot: ActionType, buff: str | None = None, active: bool = False) -> Origin:
        # Everything a pet does belongs to the ability that summoned it; the actor id tells the pet apart.
        return self.owner.origin(self.summon_slot, buff, active)

    def formula_context(self, slot: ActionType, target: Character | None = None, stacks: int = 0, elapsed: float = 0.0) -> FormulaContext:
        # Every pet formula uses the rank of the summoning ability (by_rank) and the owner's inputs.
        context = self.owner.formula_context(self.summon_slot, target, stacks, elapsed)
        return replace(context, source=self, owner=self.owner_view)

    def get_base_stat(self, stat: Stat) -> float:
        if stat in self.stat_snapshots:
            return self.stat_snapshots[stat]
        formula = self.definition.stats.get(stat)
        if formula:
            return evaluate_formula(formula, self.formula_context(ActionType.PASSIVE))
        if self.record is None:
            return 0
        # Decided linear in the owner's level; a stat that really grows has a formula from the summoning ability.
        per_level = getattr(self.record, f"{stat.value}_per_lvl", 0)
        return getattr(self.record, stat.value, 0) + per_level * (self.level - 1)

    def _bonus_growth(self, stat: Stat) -> float:
        return 0  # pets have no champion record, so no attack speed growth

    def _get_attackspeed(self) -> float:
        # Pets have no attack speed ratio: bonus attack speed scales the base value.
        base = self.get_base_stat(Stat.ATTACKSPEED_P)
        if base <= 0:
            raise DataError(f"Pet '{self.name}' needs an attackspeed stat above 0, got {base}")
        return clamp_attackspeed(base * (1 + self._get_bonus_stat(Stat.ATTACKSPEED_P)) * self._get_cripple_value())

    def get_penetration(self, dmg_sub_type: DamageSubType) -> tuple[float, float]:
        # Tibbers uses Annie's penetration (checked in game).
        return self.owner.get_penetration(dmg_sub_type)

    def resolve_damage_sub_type(self, sub_type: DamageSubType) -> DamageSubType:
        return self.owner.resolve_damage_sub_type(sub_type)

    def _adaptive_type(self, purpose: str) -> AdaptiveType:
        # A pet has no champion record; its bonus AD and AP usually tie at 0, so the owner's type decides.
        return self.owner._adaptive_type(purpose)

    def crit_source(self) -> Character:
        return self.owner

    def windup_time(self, attack_time: float) -> float:
        windup = self.definition.attack.windup or (self.record and self.record.attack_windup)
        if not windup:
            raise DataError(f"Pet '{self.name}' needs a windup: enter one or a character whose record is loaded")
        windup_max = self.definition.attack.windup_max
        return min(attack_time * windup, windup_max) if windup_max else attack_time * windup

    def _default_attack_rule(self) -> Rule:
        attack = self.definition.attack
        damage = DamageAction(type_=RuleActionType.DAMAGE, props=DamageProps(
            target=Target.TARGET,
            amount=attack.amount,
            dmg_type=attack.dmg_type,
            dmg_sub_type=attack.dmg_sub_type,
            can_crit=attack.can_crit
        ))
        return self.attack_rule([damage])
