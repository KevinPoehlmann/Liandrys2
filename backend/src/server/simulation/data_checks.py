"""The admin PUT's data checks: every entered container runs once in a mini simulation, plus static warnings."""
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from typing import Callable, Iterator

from pydantic import BaseModel

from src.server.models.ability import Ability, ChampionAbility
from src.server.models.champion import NewChampion
from src.server.models.enums import (ActionType, Actor, AdaptiveType, DamageSubType, RangeType, ResourceType,
                                     RuleActionType, Target)
from src.server.models.image import Image
from src.server.models.item import NewItem
from src.server.models.missile import missiles_named
from src.server.models.passive import ChampionPassive, Passive
from src.server.models.request import Action, Rank
from src.server.models.rule import DamageAction, DamageProps, Rule, Stage
from src.server.models.rune import NewRune
from src.server.models.summonerspell import NewSummonerspell
from src.server.simulation.character import EXTRA_SLOTS, ITEM_SLOTS, SUMMONER_SLOTS, Character
from src.server.simulation.exceptions import SimulationError, describe, located
from src.server.simulation.formula import (BUFF_PREFIXES, COOLDOWN_MULTIPLIER, MAX_LEVEL, OWNER_PREFIX, TARGET_PREFIX,
                                          evaluate_formula)
from src.server.simulation.simulation import Simulation


Container = Ability | Passive
NAME = re.compile(r"(?:\b([a-z]\w*)\.)?\b([A-Za-z_]\w*)")
# Buffs that formulas of other objects read on purpose: Garen's spins each stack Conqueror.
FOREIGN_BUFFS = {"judgment"}
NOT_FORMULAS = {"assumptions", "description"}
SETUP = "setup"  # building the characters and the start of the fight, before any action


@dataclass
class Run:
    where: str  # "rank 3, outcome 'hit'"
    caster: Callable[[], Character]
    combo: list[Action]
    stats: bool = False  # the setup run reads every stat at least once (stat timeline), the others only what they use


@dataclass
class CheckResult:
    errors: list[str] = field(default_factory=list)  # new failures: the save is rejected
    warnings: list[str] = field(default_factory=list)


@dataclass
class Failure:
    where: str
    error: SimulationError

    def __str__(self) -> str:
        return f"{self.where + ': ' if self.where else ''}{self.error}"

    @property
    def identity(self) -> tuple:
        # Without tick and action number: an edit to attack speed or a cast time moves an old error, it stays old.
        error = self.error
        origin = describe(error.origin) if error.origin else None
        return (self.where, type(error).__name__, error.phase, error.action_type, error.actor, error.champion, origin,
                error.rule, error.message)


def check(stored: BaseModel, merged: BaseModel) -> CheckResult:
    """Failures the save brings in are errors; failures the stored document had already are only warnings, so an
    ability a patch broke doesn't block saving another one."""
    failures = _all_failures(merged)
    failed_before = _all_failures(stored, only=set(failures)) if failures else {}
    # A broken stored setup hides how the other containers did before, so their failures can't count as new.
    setup_hid_them = SETUP in failed_before
    new, old, unknown = {}, {}, {}
    for label, errors in failures.items():
        # Compared by error, not by label: a save that fixes one error but adds another in the same container is new.
        before = {failure.identity for failure in failed_before.get(label, [])}
        fresh = [str(failure) for failure in errors if failure.identity not in before]
        if not fresh:
            old[label] = str(errors[0])
        elif setup_hid_them and label != SETUP:
            unknown[label] = fresh[0]
        else:
            new[label] = fresh[0]
    warnings = ([f"Fails already before this save: {line}" for line in _grouped(old)]
                + [f"Fails, unknown whether before this save (its setup failed): {line}" for line in _grouped(unknown)]
                + static_warnings(merged))
    return CheckResult(errors=_grouped(new), warnings=warnings)


def _grouped(failures: dict[str, str]) -> list[str]:
    # A broken passive or buff fails every container's run with the same message.
    labels = defaultdict(list)
    for label, error in failures.items():
        labels[error].append(label)
    return [f"{', '.join(names)}: {error}" for error, names in labels.items()]


def dry_run(document: BaseModel, only: set[str] | None = None) -> dict[str, str]:
    """Container label -> the first error of its runs."""
    return {label: str(errors[0]) for label, errors in _all_failures(document, only).items()}


def _all_failures(document: BaseModel, only: set[str] | None = None) -> dict[str, list[Failure]]:
    failures = {}
    for label, runs in _runs(document):
        if only is not None and label not in only and label != SETUP:
            continue
        errors = [Failure(run.where, error) for run in runs if (error := _failure(run))]
        if errors:
            failures[label] = errors
        if SETUP in failures:  # every other run would fail the same way
            break
    return failures


def _failure(run: Run) -> SimulationError | None:
    try:
        Simulation(run.caster(), _dummy_character(), enforce_stage_conditions=False, record_stats=run.stats).do_combo(run.combo)
    except Exception as error:
        return located(error)
    return None


def _runs(document: BaseModel) -> Iterator[tuple[str, list[Run]]]:
    if isinstance(document, NewChampion):
        yield from _champion_runs(document)
    elif isinstance(document, NewItem):
        active = [(document.active, ITEM_SLOTS[0])] if document.active else []
        yield from _equipment_runs(document.name, active, document.containers, lambda: _carrier(document))
    elif isinstance(document, NewRune):
        yield from _equipment_runs(document.name, [], document.containers, lambda: _carrier(document))
    elif isinstance(document, NewSummonerspell):
        yield from _equipment_runs(document.name, [(document.ability, SUMMONER_SLOTS[0])], [],
                                   lambda: _carrier(document))
    else:
        raise TypeError(f"No data checks for {type(document).__name__}")


def _carrier(document: BaseModel) -> Character:
    """The character that holds the document: the champion itself at max ranks, or the dummy with the equipment."""
    if isinstance(document, NewChampion):
        return Character(document, MAX_LEVEL, _max_ranks(document), [], require_validated=False)
    if isinstance(document, NewItem):
        return _dummy_character(items=[document])
    if isinstance(document, NewRune):
        return _dummy_character(runes=[document])
    if isinstance(document, NewSummonerspell):
        return _dummy_character(summonerspells=[document])
    raise TypeError(f"No data checks for {type(document).__name__}")


def _max_ranks(champion: NewChampion) -> Rank:
    return Rank(q=champion.q.maxrank, w=champion.w.maxrank, e=champion.e.maxrank, r=champion.r.maxrank)


def _champion_runs(champion: NewChampion) -> Iterator[tuple[str, list[Run]]]:
    max_ranks = _max_ranks(champion)

    def caster(ranks: Rank) -> Callable[[], Character]:
        return lambda: Character(champion, MAX_LEVEL, ranks, [], require_validated=False)

    yield SETUP, [Run("", caster(max_ranks), [], stats=True)]
    if _is_entered(champion.passive):
        yield "passive", [Run("", caster(max_ranks), _attacks(3) + _enemy_turn())]
    slots = [(slot, getattr(champion, slot.value), slot) for slot in (ActionType.Q, ActionType.W, ActionType.E, ActionType.R)]
    slots += [(slot, extra, extra.rank_from) for slot, extra in zip(EXTRA_SLOTS, champion.extra_abilities)]
    for slot, ability, rank_slot in slots:
        if not _is_entered(ability):
            continue
        # The other slots stay at their max rank, so references like `q.TumbleCDReduction` have a rank.
        # An extra ability has the rank of its `rank_from` slot, whatever its own `maxrank` says.
        if ability.unranked:  # always rank 1, so one run is enough
            casters = [("", caster(max_ranks))]
        else:
            casters = [(f"rank {rank}", caster(max_ranks.copy(update={rank_slot.value: rank})))
                       for rank in range(1, getattr(max_ranks, rank_slot.value) + 1)]
        runs = [Run(", ".join(filter(None, (label, where))), make_caster, combo + _attacks(2) + _enemy_turn())
                for label, make_caster in casters for where, combo in _cast_combos(ability, slot)]
        yield _extra_label(ability.key) if slot in EXTRA_SLOTS else slot.value.upper(), runs


def _extra_label(key: str) -> str:
    # Keys are free text: a bare "setup" or "passive" would pass for the fixed labels.
    return f"extra '{key}'"


def _equipment_runs(name: str, actives: list[tuple[Ability, ActionType]], passives: list[Container],
                    caster: Callable[[], Character]) -> Iterator[tuple[str, list[Run]]]:
    # The dummy's own Q comes first, so "after an ability cast" rules (Spellblade) run too.
    tail = [_action(ActionType.Q)] + _attacks(3) + _enemy_turn()
    yield SETUP, [Run("", caster, [], stats=True)]
    runs = [Run(where, caster, combo + tail) for ability, slot in actives if _is_entered(ability)
            for where, combo in _cast_combos(ability, slot)]
    if any(_is_entered(passive) for passive in passives):
        runs.append(Run("", caster, tail))
    if runs:
        yield name, runs


def _cast_combos(ability: Ability, slot: ActionType) -> list[tuple[str, list[Action]]]:
    """One combo per outcome: every stage once, each with its n-th outcome (or its first, if it has fewer)."""
    count = max([len(stage.outcomes) for stage in ability.stages] + [1])
    combos = []
    for n in range(count):
        outcomes = [stage.outcomes[n] if n < len(stage.outcomes) else None for stage in ability.stages]
        where = f"outcome '{'/'.join(outcome for outcome in outcomes if outcome)}'" if count > 1 else ""
        combos.append((where, [_action(slot, outcome) for outcome in outcomes]))
    return combos


def _is_entered(container: Container) -> bool:
    # An ability without stages can't be cast, but its rules, stats and buffs still work (Vayne's Silver Bolts).
    return bool(getattr(container, "stages", None) or container.rules or container.stats or container.buffs)


def _action(slot: ActionType, outcome: str | None = None, actor: Actor = Actor.BLUE) -> Action:
    target = Actor.RED if actor == Actor.BLUE else Actor.BLUE
    return Action(actor=actor, target=target, action_type=slot, outcome=outcome)


def _attacks(count: int) -> list[Action]:
    return [_action(ActionType.BA) for _ in range(count)]


def _enemy_turn() -> list[Action]:
    # The dummy attacks and casts at the caster, so its on-get-hit and on-damage-taken rules run too (Thornmail).
    return [_action(ActionType.BA, actor=Actor.RED), _action(ActionType.Q, actor=Actor.RED)]


def _dummy_character(**equipment) -> Character:
    return Character(_dummy_champion(), MAX_LEVEL, Rank(q=5, w=5, e=5, r=3), equipment.pop("items", []),
                     require_validated=False, **equipment)


def _dummy_champion() -> NewChampion:
    """An average melee champion with a plain damaging Q: the target of every check and the carrier of equipment."""
    image = Image(full="", group="")
    strike = DamageAction(type_=RuleActionType.DAMAGE, props=DamageProps(target=Target.TARGET, amount="10"))
    q = ChampionAbility(name="Dummy Strike", maxrank=5, image=image, validated=True,
                        stages=[Stage(rules=[Rule(actions=[strike])])])
    return NewChampion(
        key="dummy", name="Dummy", champion_id="Dummy", patch="", range_type=RangeType.MELEE,
        adaptive_type=AdaptiveType.PHYSICAL, resource_type=ResourceType.MANA,
        hp=650, hp_per_lvl=105, ad=60, ad_per_lvl=3.5, mana=400, mana_per_lvl=25, movementspeed=340,
        armor=32, armor_per_lvl=4.5, mr=32, mr_per_lvl=2, attackrange=125, hp_regen=1.6, hp_regen_per_lvl=0.1,
        mana_regen=1.6, mana_regen_per_lvl=0.1, attackspeed=0.625, attackspeed_ratio=0.625, attackspeed_per_lvl=0.03,
        attack_windup=0.2, windup_modifier=1, missile_speed=0,
        passive=ChampionPassive(name="", image=image), q=q,
        w=ChampionAbility(name="", maxrank=5, image=image), e=ChampionAbility(name="", maxrank=5, image=image),
        r=ChampionAbility(name="", maxrank=3, image=image), image=image)


def static_warnings(document: BaseModel) -> list[str]:
    containers = list(_labeled_containers(document))
    slot_values = _slot_values(document)
    known_buffs = {buff.name for _, container, _, _ in containers for buff in _buffs(container)}
    many_inputs = {declared.name for _, container, _, _ in containers for declared in container_inputs(container)
                   if declared.many}
    warnings = []
    for label, container, values, action_slot in containers:
        def names_read(formula: str) -> Iterator[tuple[str, str]]:
            return _names_read(formula, "", values, slot_values, set())

        # An item's cooldown gets no haste (Character.get_cooldown_multiplier), so nothing is applied twice.
        if (isinstance(container, Ability) and action_slot is not None and action_slot not in ITEM_SLOTS
                and any(not slot and name == COOLDOWN_MULTIPLIER for slot, name in names_read(container.cooldown))
                and _haste_applied_twice(document, container, action_slot)):
            warnings.append(f"{label}: the cooldown uses {COOLDOWN_MULTIPLIER} (directly or through a named value), "
                            "but the simulation applies ability haste to the cooldown again")
        hand_made = container.dict(include=container.HAND_MADE - NOT_FORMULAS)
        unknown = sorted(_buff_names({name for text in _strings(hand_made) for _, name in names_read(text)}) - known_buffs - FOREIGN_BUFFS)
        if unknown:
            warnings.append(f"{label}: formulas read buffs nobody here defines (0 then, a typo?): {', '.join(unknown)}")
        warnings += [f"{label}: {problem}" for problem in _dead_references(container, known_buffs, many_inputs)]
        warnings += [f"{label}: {problem}" for problem in _missile_problems(container, document)]
    return warnings + _pets_without_record(document)


class _FixedHaste:
    """The character with its haste factor (`cooldown_multiplier`) fixed to a chosen value."""

    def __init__(self, character: Character, multiplier: float) -> None:
        self._character = character
        self._multiplier = multiplier

    def __getattr__(self, name: str):
        return getattr(self._character, name)

    def get_cooldown_multiplier(self, slot: ActionType) -> float:
        return self._multiplier


def _haste_applied_twice(document: BaseModel, ability: Ability, slot: ActionType) -> bool:
    """Whether the cooldown changes with the haste factor that the Character multiplies onto it. Reading it is fine
    if it cancels out: Aphelios' `GravitumQCD / cooldown_multiplier` divides Riot's haste back out of the value."""
    try:
        context = _carrier(document).formula_context(slot)
        first, second = (evaluate_formula(ability.cooldown, replace(context, source=_FixedHaste(context.source, haste)))
                         for haste in (1.0, 0.5))
    except Exception:
        return True  # can't tell, so the name read stays suspicious; the dry run reports the broken formula
    return not math.isclose(first, second)


def _missile_problems(container: Container, document: BaseModel) -> list[str]:
    known = set(document.missiles) if isinstance(document, NewChampion) else set()
    problems = [f"no missile '{name}' in this patch (only champions have missiles; the simulation stops on it)"
                for name in sorted(missiles_named(container) - known)]
    doubled = {rule.missile for rule, _ in _rules(container) if rule.missile
               and not all(map(_is_zero, (rule.speed, rule.acceleration, rule.min_speed, rule.max_speed)))}
    problems += [f"missile '{name}' replaces the rule's speed formulas, which are ignored" for name in sorted(doubled)]
    return problems


def _pets_without_record(document: BaseModel) -> list[str]:
    # The loader fetches a pet's record only for pets already entered, so a new one waits for its next run.
    if not isinstance(document, NewChampion):
        return []
    return [f"Pet '{pet.name}': no record of '{pet.character}' yet; the next loader run fetches it, until then its "
            f"stats without a formula are 0" for container in document.containers if isinstance(container, Ability)
            for pet in container.pets if pet.character and pet.character not in document.pet_records]


def _labeled_containers(document: BaseModel) -> Iterator[tuple[str, Container, dict[str, str], ActionType | None]]:
    """Label, container, the named values it reads, and the slot it is cast from (None if it can't be cast)."""
    if isinstance(document, NewChampion):
        yield "passive", document.passive, document.passive.values, None
        for slot in (ActionType.Q, ActionType.W, ActionType.E, ActionType.R):
            ability = getattr(document, slot.value)
            yield slot.value.upper(), ability, ability.values, slot
        for slot, extra in zip(EXTRA_SLOTS, document.extra_abilities):
            yield _extra_label(extra.key), extra, extra.values, slot
    elif isinstance(document, NewItem):
        # An item's active and passives share the item's values and each other's, in the Character's order.
        shared = document.values
        for container in [*document.passives, *([document.active] if document.active else [])]:
            shared = shared | container.values
        for container in document.containers:
            slot = ITEM_SLOTS[0] if container is document.active else None
            yield f"{document.name} {container.name}", container, shared, slot
    elif isinstance(document, NewSummonerspell):
        yield document.name, document.ability, document.ability.values, SUMMONER_SLOTS[0]
    else:
        for container in document.containers:
            yield document.name, container, container.values, None


def _slot_values(document: BaseModel) -> dict[str, dict[str, str]]:
    """The named values a slot prefix (`q.`, `passive.`, `x1.`) reads."""
    if not isinstance(document, NewChampion):
        return {}
    slots = {slot: getattr(document, slot).values for slot in ("passive", "q", "w", "e", "r")}
    return slots | {slot.value: extra.values for slot, extra in zip(EXTRA_SLOTS, document.extra_abilities)}


def _names_read(formula: str, context: str, values: dict[str, str], slot_values: dict[str, dict[str, str]],
                seen: set[str]) -> Iterator[tuple[str, str]]:
    """Every (slot, name) the formula reads, also through the named values it reads. `context` is the slot whose
    values a bare name means ("" for the container itself)."""
    for slot, name in NAME.findall(formula):
        yield slot, name
        owner = slot or context
        own = slot_values.get(slot, {}) if slot else values
        key = f"{owner}.{name}"
        if name in own and key not in seen:
            seen.add(key)
            yield from _names_read(own[name], owner, own, slot_values, seen)


def _buff_names(names: set[str]) -> set[str]:
    buffs = set()
    for name in names:
        name = name.removeprefix(TARGET_PREFIX).removeprefix(OWNER_PREFIX)
        for prefix in BUFF_PREFIXES:
            if name.startswith(prefix):
                buffs.add(name.removeprefix(prefix))
    return buffs


def _dead_references(container: Container, known_buffs: set[str], many_inputs: set[str]) -> Iterator[str]:
    """References the model can't check that make a rule or buff silently do nothing."""
    for rule, in_stage in _rules(container):
        if rule.outcome is not None and not in_stage:
            yield f"outcome '{rule.outcome}' only filters a stage's rules, this rule ignores it"
        if rule.for_each is not None and rule.for_each not in many_inputs:
            yield f"for_each '{rule.for_each}' is no `many` input here, so the rule never runs"
    for buff in _buffs(container):
        if _is_zero(buff.duration):
            yield f"{buff.name}: duration 0 ends the buff after the tick it starts in; endless is 'inf'"
        if buff.stack_decay is not None and buff.max_stacks == 1:
            yield f"{buff.name}: stack_decay does nothing with max_stacks 1, the only stack ends with the duration"
        for entry in buff.slowed_while:
            if entry.buff not in known_buffs:
                yield f"{buff.name}: slowed_while buff '{entry.buff}' is defined nowhere here, so it never slows"


def _is_zero(formula: str) -> bool:
    # A literal only ("0.0", " 0"); "0 * x" stays unknown.
    try:
        return float(formula) == 0
    except ValueError:
        return False


def _rules(container: Container) -> Iterator[tuple[Rule, bool]]:
    """Every rule of the container, and whether it sits in a stage."""
    for stage in getattr(container, "stages", []):
        yield from ((rule, True) for rule in stage.rules)
    yield from ((rule, False) for rule in container.rules)
    for pet in getattr(container, "pets", []):
        yield from ((rule, False) for rule in pet.passive.rules)
    for buff in _buffs(container):
        yield from ((rule, False) for rule in buff.rules)


def container_inputs(container: Container) -> Iterator:
    yield from container.inputs
    for pet in getattr(container, "pets", []):
        yield from pet.passive.inputs


def _buffs(container: Container) -> Iterator:
    yield from container.buffs
    for pet in getattr(container, "pets", []):
        yield from pet.passive.buffs


def _strings(value) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, inner in value.items():
            if key not in NOT_FORMULAS:
                yield from _strings(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _strings(inner)
