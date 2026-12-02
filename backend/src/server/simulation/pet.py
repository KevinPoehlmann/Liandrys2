from dataclasses import replace
import math

from src.server.models.enums import ActionType, CostResource, DamageSubType, RuleActionType, Stat, Target
from src.server.models.result import Origin
from src.server.models.pet import Pet, PetRecord
from src.server.models.rule import DamageAction, DamageProps, Rule
from src.server.simulation.character import MISSED_ATTACK, Character
from src.server.simulation.exceptions import DataError
from src.server.simulation.formula import FormulaContext, evaluate_formula


class PetCharacter(Character):
    """A summoned unit: stats come from formulas, it has a passive and a basic attack but no abilities."""
    is_champion: bool = False

    @property
    def is_ranged(self) -> bool:
        return self.attack_missile_speed() > 0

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
        self.extra_slots: dict = {}
        self.record: PetRecord | None = owner.champion.pet_records.get(definition.character or "")
        self._setup(owner.level, [], {}, {})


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
        return replace(context, source=self, owner=self.owner)

    def get_base_stat(self, stat: Stat) -> float:
        formula = self.definition.stats.get(stat)
        if formula:
            return evaluate_formula(formula, self.formula_context(ActionType.PASSIVE))
        if self.record is None:
            return 0
        # Decided linear in the owner's level; a stat that really grows has a formula from the summoning ability.
        per_level = getattr(self.record, f"{stat.value}_per_lvl", 0)
        return getattr(self.record, stat.value, 0) + per_level * (self.level - 1)

    def _get_bonus_attackspeed(self) -> float:
        return self._get_bonus_stat(Stat.ATTACKSPEED_P)  # no level growth: pets have no champion record

    def _get_attackspeed(self) -> float:
        # Pets have no attack speed ratio: bonus attack speed scales the base value.
        base = self.get_base_stat(Stat.ATTACKSPEED_P)
        if base <= 0:
            raise DataError(f"Pet '{self.name}' needs an attackspeed stat above 0, got {base}")
        return base * (1 + self._get_bonus_stat(Stat.ATTACKSPEED_P)) * self._get_cripple_value()

    def get_penetration(self, dmg_sub_type: DamageSubType) -> tuple[float, float]:
        # Tibbers uses Annie's penetration (checked in game).
        return self.owner.get_penetration(dmg_sub_type)

    def resolve_damage_sub_type(self, sub_type: DamageSubType) -> DamageSubType:
        return self.owner.resolve_damage_sub_type(sub_type)

    def windup_time(self, attack_time: float) -> float:
        windup = self.definition.attack.windup or (self.record and self.record.attack_windup)
        if not windup:
            raise DataError(f"Pet '{self.name}' needs a windup: enter one or a character whose record is loaded")
        return attack_time * windup

    def _basic_attack_rule(self, blinded: bool) -> Rule:
        if blinded:
            return MISSED_ATTACK
        attack = self.definition.attack
        damage = DamageAction(type_=RuleActionType.DAMAGE, props=DamageProps(
            target=Target.TARGET,
            amount=attack.amount,
            dmg_type=attack.dmg_type,
            dmg_sub_type=attack.dmg_sub_type
        ))
        return Rule(actions=[damage], speed=str(self.attack_missile_speed()))
