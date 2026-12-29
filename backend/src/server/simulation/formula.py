import ast
import keyword
import math
import operator
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import lru_cache
from types import CodeType
from typing import Protocol

from src.server.models.enums import MAX_LEVEL, ActionType, Stat, UnitKind
from src.server.simulation.exceptions import DataError


TARGET_PREFIX = "target_"
OWNER_PREFIX = "owner_"
STACKS_PREFIX = "stacks_"
ELAPSED_PREFIX = "elapsed_"
REMAINING_PREFIX = "remaining_"
# The variables that read a buff by name: `stacks_<buff>`, `elapsed_<buff>`, `remaining_<buff>`.
BUFF_PREFIXES = (STACKS_PREFIX, ELAPSED_PREFIX, REMAINING_PREFIX)
COOLDOWN_MULTIPLIER = "cooldown_multiplier"
# Hijack: a stolen ult without AP ratios gets 0.6 % AP per 1 % total AD and 0.4 % AP per 1 % bonus AD (wiki).
# Base AD is a part of total AD, so it counts like total AD (assumed, no ult uses it alone).
AD_AS_AP = {"ad": 0.6, "base_ad": 0.6, "bonus_ad": 0.4}


class FormulaError(DataError):
    pass


class FormulaRecursionError(FormulaError):
    """Raised once at the bottom and passed up unchanged, so the hundreds of levels don't each add their formula."""


class StatSource(Protocol):
    level: int
    current_hp: float
    hp_before_hit: float
    kind: UnitKind
    is_ranged: bool

    def get_stat(self, stat: Stat) -> float: ...
    def get_base_stat(self, stat: Stat) -> float: ...
    def get_item_growth_attackspeed(self) -> float: ...
    def get_points(self, slot: ActionType) -> int: ...
    def get_buff_stacks(self, buff: str) -> int: ...
    def get_buff_elapsed(self, buff: str) -> float: ...
    def get_buff_remaining(self, buff: str) -> float: ...
    def get_cooldown(self, slot: ActionType) -> float: ...
    def get_cooldown_multiplier(self, slot: ActionType) -> float: ...


class ValueSource(Protocol):
    """Whoever owns the containers: named values, ranks and max ranks per slot (pets ask their owner)."""

    def named_values(self, slot: ActionType) -> Mapping[str, str]: ...
    def get_rank(self, slot: ActionType) -> int: ...
    def get_max_rank(self, slot: ActionType) -> int: ...


def _total(stat: Stat) -> Callable[[StatSource], float]:
    return lambda source: source.get_stat(stat)

def _base(stat: Stat) -> Callable[[StatSource], float]:
    return lambda source: source.get_base_stat(stat)

# Bonus is everything that is not base: items, runes and buffs alike.
def _bonus(stat: Stat) -> Callable[[StatSource], float]:
    return lambda source: source.get_stat(stat) - source.get_base_stat(stat)

# Below 0 (overkill) a unit has no health left to scale with: Mist's Edge deals 0, not negative damage.
def _current_hp(source: StatSource) -> float:
    return max(source.current_hp, 0.0)

def _missing_hp(source: StatSource) -> float:
    return source.get_stat(Stat.HP) - _current_hp(source)

def _missing_hp_percent(source: StatSource) -> float:
    return _missing_hp(source) / source.get_stat(Stat.HP)

# Slows push total movement speed below base; what scales with bonus movement speed doesn't go negative (Hecarim P).
def _bonus_movespeed(source: StatSource) -> float:
    return max(0.0, _bonus(Stat.MOVESPEED)(source))


STAT_VARIABLES: dict[str, Callable[[StatSource], float]] = {
    "ad": _total(Stat.AD), "base_ad": _base(Stat.AD), "bonus_ad": _bonus(Stat.AD),
    "ap": _total(Stat.AP), "bonus_ap": _bonus(Stat.AP),
    "armor": _total(Stat.ARMOR), "bonus_armor": _bonus(Stat.ARMOR),
    "mr": _total(Stat.MR), "bonus_mr": _bonus(Stat.MR),
    "max_hp": _total(Stat.HP), "base_hp": _base(Stat.HP), "bonus_hp": _bonus(Stat.HP),
    "current_hp": _current_hp,
    "current_hp_percent": lambda source: _current_hp(source) / source.get_stat(Stat.HP),
    "hp_before_hit": lambda source: max(source.hp_before_hit, 0.0),  # Dark Harvest's threshold
    "missing_hp": _missing_hp,
    "missing_hp_percent": _missing_hp_percent,
    "max_mana": _total(Stat.MANA), "base_mana": _base(Stat.MANA), "bonus_mana": _bonus(Stat.MANA),
    "attackspeed": _total(Stat.ATTACKSPEED_P), "base_attackspeed": _base(Stat.ATTACKSPEED_P),
    "bonus_attackspeed": _total(Stat.BONUS_ATTACKSPEED_P),
    "item_growth_attackspeed": lambda source: source.get_item_growth_attackspeed(),  # Garen E's spins
    "lethality": _total(Stat.LETHALITY),
    "life_steal": _total(Stat.LIFE_STEAL_P),
    "heal_shield_power": _total(Stat.HEAL_N_SHIELD_P),
    "armor_pen_percent": _total(Stat.ARMOR_PEN_P),
    "magic_pen": _total(Stat.MAGIC_PEN),
    "magic_pen_percent": _total(Stat.MAGIC_PEN_P),
    "ability_haste": _total(Stat.ABILITY_HASTE),
    "crit_chance": _total(Stat.CRIT_P),
    "crit_damage": _total(Stat.CRIT_DAMAGE), "bonus_crit_damage": _bonus(Stat.CRIT_DAMAGE),
    "movespeed": _total(Stat.MOVESPEED), "bonus_movespeed": _bonus_movespeed,
    "bonus_attack_range": _bonus(Stat.ATTACK_RANGE),
    "ranged": lambda source: 1 if source.is_ranged else 0,  # melee/ranged values (Mist's Edge)
}

# Epic monsters are large monsters, and both are monsters (wiki: Monster), so "against monsters" reads one flag.
KIND_VARIABLES: dict[str, frozenset[UnitKind]] = {
    "is_champion": frozenset({UnitKind.CHAMPION}),  # 0 for pets (Thornmail's Grievous Wounds)
    "is_pet": frozenset({UnitKind.PET}),
    "is_minion": frozenset({UnitKind.MINION}),
    "is_monster": frozenset({UnitKind.MONSTER, UnitKind.LARGE_MONSTER, UnitKind.EPIC_MONSTER}),
    "is_large_monster": frozenset({UnitKind.LARGE_MONSTER, UnitKind.EPIC_MONSTER}),
    "is_epic_monster": frozenset({UnitKind.EPIC_MONSTER}),
    "is_structure": frozenset({UnitKind.STRUCTURE}),
}

def _is_kind(kinds: frozenset[UnitKind]) -> Callable[[StatSource], float]:
    return lambda source: 1 if source.kind in kinds else 0

STAT_VARIABLES |= {name: _is_kind(kinds) for name, kinds in KIND_VARIABLES.items()}

RANK_VARIABLES = {f"rank_{slot.value.lower()}": slot for slot in (ActionType.Q, ActionType.W, ActionType.E, ActionType.R)}
# `q.TumbleCDReduction` reads a named value of another container.
SLOT_PREFIXES = {slot.value: slot for slot in ActionType if slot != ActionType.BA}


@dataclass
class FormulaContext:
    source: StatSource
    target: StatSource | None = None
    owner: StatSource | None = None  # the summoner, inside pet formulas
    rank: int = 0
    max_rank: int = 0
    stacks: int = 0
    elapsed: float = 0.0
    crit: float = 0.0  # in an attack's rules: 1/0 for a picked crit, else the crit chance; 0 outside attacks
    slot: ActionType | None = None
    scenario: dict[str, float] = field(default_factory=dict)
    event_values: dict[str, float] = field(default_factory=dict)
    distance: float = 0  # between the two champions, edge to edge like attack range
    center_distance: float = 0  # center to center: unit-targeted spells, auras (Javelin Toss' damage)
    flight_distance: float = 0  # caster's center to the target's hitbox: a missile's path (Jinx R, Ashe R)
    values: ValueSource | None = None
    ad_to_ap: bool = False  # the caster's AD reads as AP (AD_AS_AP)
    resolving: tuple[tuple[ActionType | None, str], ...] = ()  # named values being evaluated, to catch cycles


class SlotValues:
    """What `q` stands for in `q.TumbleCDReduction`: the named values of that slot, at that slot's rank."""

    def __init__(self, context: FormulaContext, slot: ActionType) -> None:
        self._context = context
        self._slot = slot

    def __getattr__(self, name: str) -> float:
        owner = self._context.values
        context = replace(self._context, slot=self._slot, rank=owner.get_rank(self._slot),
                          max_rank=owner.get_max_rank(self._slot))
        value = _named_value(context, name)
        if value is None:
            raise FormulaError(f"Unknown named value '{self._slot.value}.{name}'")
        return value


def _named_value(context: FormulaContext, name: str) -> float | None:
    if context.values is None or context.slot is None:
        return None
    formula = context.values.named_values(context.slot).get(name)
    if formula is None:
        return None
    key = (context.slot, name)
    if key in context.resolving:
        raise FormulaError(f"Named value '{name}' refers to itself")
    # Riot's values are written from the champion's view: Tibbers' TibbersAuraDamage scales with Annie's AP.
    if context.owner is not None:
        context = replace(context, source=context.owner, owner=None)
    return evaluate_formula(formula, replace(context, resolving=context.resolving + (key,)))


class FormulaNamespace(Mapping[str, float]):
    """Resolves variables lazily, so a formula only computes the stats it uses."""

    def __init__(self, context: FormulaContext) -> None:
        self._context = context
        self._fixed = self._fixed_values(context)

    @staticmethod
    def _fixed_values(context: FormulaContext) -> dict[str, float]:
        ranks = {name: context.source.get_points(slot) for name, slot in RANK_VARIABLES.items()}
        return {
            "level": context.source.level,
            "rank": context.rank,
            "stacks": context.stacks,
            "elapsed": context.elapsed,
            "crit": context.crit,
            "distance": context.distance,
            "center_distance": context.center_distance,
            "flight_distance": context.flight_distance,
        } | ranks | context.scenario | context.event_values

    def __getitem__(self, name: str) -> float:
        if name in self._fixed:
            return self._fixed[name]
        if self._context.ad_to_ap and (converted := self._ad_as_ap(name)) is not None:
            return converted
        if name == "cooldown":
            return self._slot_value(name, self._context.source.get_cooldown)
        if name == COOLDOWN_MULTIPLIER:
            return self._slot_value(name, self._context.source.get_cooldown_multiplier)
        if name.startswith(TARGET_PREFIX):
            return self._read_other(self._context.target, TARGET_PREFIX, name)
        if name.startswith(OWNER_PREFIX):
            return self._read_other(self._context.owner, OWNER_PREFIX, name)
        try:
            return self._read(self._context.source, name)
        except KeyError:
            return self._read_named(name)

    def _read_named(self, name: str) -> float | SlotValues:
        value = _named_value(self._context, name)
        if value is not None:
            return value
        if name in SLOT_PREFIXES and self._context.values is not None:
            return SlotValues(self._context, SLOT_PREFIXES[name])
        raise KeyError(name)

    def _ad_as_ap(self, name: str) -> float | None:
        # Only the caster's AD: in a pet's formula that's `owner_ad`, the pet's own `ad` stays.
        caster = self._context.owner
        if caster is not None:
            if not name.startswith(OWNER_PREFIX):
                return None
            name = name.removeprefix(OWNER_PREFIX)
        else:
            caster = self._context.source
        ratio = AD_AS_AP.get(name)
        return None if ratio is None else ratio * STAT_VARIABLES["ap"](caster)

    def _slot_value(self, name: str, read: Callable[[ActionType], float]) -> float:
        # `cooldown` is in seconds after haste (Vladimir's Crimson Rush fills with Transfusion's cooldown);
        # `cooldown_multiplier` is Riot's haste factor for its own values (Miss Fortune's Love Tap refund).
        if self._context.slot is None:
            raise KeyError(name)
        return read(self._context.slot)

    def _read_other(self, actor: StatSource | None, prefix: str, name: str) -> float:
        if actor is None:
            raise KeyError(name)
        return self._read(actor, name.removeprefix(prefix))

    @staticmethod
    def _read(actor: StatSource, name: str) -> float:
        if name.startswith(STACKS_PREFIX):
            return actor.get_buff_stacks(name.removeprefix(STACKS_PREFIX))
        if name.startswith(ELAPSED_PREFIX):
            return actor.get_buff_elapsed(name.removeprefix(ELAPSED_PREFIX))
        if name.startswith(REMAINING_PREFIX):
            return actor.get_buff_remaining(name.removeprefix(REMAINING_PREFIX))
        if name in STAT_VARIABLES:
            return STAT_VARIABLES[name](actor)
        raise KeyError(name)

    def __iter__(self) -> Iterator[str]:
        return iter(self._fixed)

    def __len__(self) -> int:
        return len(self._fixed)


def _by_rank(context: FormulaContext) -> Callable[..., float]:
    def by_rank(*values: float) -> float:
        if context.max_rank == 0:
            raise FormulaError("by_rank is only available in abilities")
        if len(values) != context.max_rank:
            raise FormulaError(f"by_rank needs {context.max_rank} values (one per rank), got {len(values)}")
        if not 1 <= context.rank <= context.max_rank:
            raise FormulaError(f"by_rank used at rank {context.rank}, the ability is not learned")
        return values[context.rank - 1]
    return by_rank


def _by_level(context: FormulaContext) -> Callable[..., float]:
    def by_level(*values: float) -> float:
        if len(values) != MAX_LEVEL:
            raise FormulaError(f"by_level needs {MAX_LEVEL} values (one per level), got {len(values)}")
        if not 1 <= context.source.level <= MAX_LEVEL:
            raise FormulaError(f"by_level used at level {context.source.level}, levels go from 1 to {MAX_LEVEL}")
        return values[context.source.level - 1]
    return by_level


FUNCTION_NAMES = {"min", "max", "floor", "inf", "by_rank", "by_level"}
# What simulation.py puts into a triggered rule's event values.
EVENT_VALUES = {"damage", "health_damage", "dealer_champion", "physical", "magic", "true", "cc", "dot", "each", "channeled"}
RESERVED_NAMES = {"level", "rank", "stacks", "elapsed", "crit", "distance", "center_distance", "flight_distance",
                  "cooldown", COOLDOWN_MULTIPLIER, *RANK_VARIABLES, *STAT_VARIABLES, *SLOT_PREFIXES, *FUNCTION_NAMES, *EVENT_VALUES}
RESERVED_PREFIXES = (TARGET_PREFIX, OWNER_PREFIX, *BUFF_PREFIXES, "tag_", "status_")


def is_reserved(name: str) -> bool:
    """Scenario inputs are read before every other variable but the event values, so a clash hides one of them."""
    return keyword.iskeyword(name) or name in RESERVED_NAMES or name.startswith(RESERVED_PREFIXES)


def is_equal(first: float, second: float) -> bool:
    # Heals and regeneration leave float noise: a full-health check must still hold.
    return math.isclose(first, second, abs_tol=1e-9)


COMPARISONS: dict[str, Callable[[float, float], bool]] = {
    "Lt": operator.lt, "LtE": operator.le, "Gt": operator.gt, "GtE": operator.ge,
    "Eq": is_equal, "NotEq": lambda first, second: not is_equal(first, second),
}


def _compare(operators: tuple[str, ...], *operands: float) -> bool:
    return all(COMPARISONS[name](first, second) for name, first, second in zip(operators, operands, operands[1:]))


def _table_entry(table: list[float], index: float) -> float:
    # Python would read a negative index from the end: rank 0 in `[...][rank - 1]` gave the last rank's value.
    if not 0 <= index < len(table) or index != int(index):
        raise FormulaError(f"Table index {index:g} is no whole number from 0 to {len(table) - 1}")
    return table[int(index)]


# Names a formula can't write (no `__`), put in by `_Rewrite` after the syntax check.
TABLE_ENTRY, COMPARE = "__table_entry", "__compare"


class _Rewrite(ast.NodeTransformer):
    """Tables and comparisons run through `_table_entry` and `_compare` instead of Python's own rules."""

    def visit_Subscript(self, node: ast.Subscript) -> ast.Call:
        self.generic_visit(node)
        return ast.Call(func=ast.Name(TABLE_ENTRY, ast.Load()), args=[node.value, node.slice], keywords=[])

    def visit_Compare(self, node: ast.Compare) -> ast.Call:
        self.generic_visit(node)
        operators = ast.Constant(tuple(type(operator_).__name__ for operator_ in node.ops))
        return ast.Call(func=ast.Name(COMPARE, ast.Load()), args=[operators, node.left, *node.comparators], keywords=[])


CALLABLE_NAMES = FUNCTION_NAMES - {"inf"}
# No `**`: `9 ** 9 ** 9` on integers runs practically forever.
ALLOWED_NODES = (ast.Expression, ast.Constant, ast.Name, ast.Load, ast.Attribute, ast.Call, ast.BinOp, ast.UnaryOp,
                 ast.Compare, ast.IfExp, ast.List, ast.Subscript,  # tables like `[0.6, 0.7][stacks_tibbers_enrage]`
                 ast.Add, ast.Sub, ast.Mult, ast.Div, ast.USub, ast.UAdd,
                 ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq)
TABLES_ONLY = "a list is only allowed as a table: [a, b, c][index]"


def _syntax_problem(node: ast.AST) -> str | None:
    if not isinstance(node, ALLOWED_NODES):
        return f"'{type(node).__name__}' is not allowed"
    if isinstance(node, ast.Constant) and type(node.value) not in (int, float):
        return f"only numbers are allowed, not {node.value!r}"
    if isinstance(node, ast.Name) and node.id.startswith("__"):
        return f"name '{node.id}' is not allowed"
    if isinstance(node, ast.Attribute) and not (
            isinstance(node.value, ast.Name) and node.value.id in SLOT_PREFIXES and not node.attr.startswith("_")):
        return "a '.' is only allowed after a slot prefix (q.BaseDamage)"
    if isinstance(node, ast.Call) and not (
            isinstance(node.func, ast.Name) and node.func.id in CALLABLE_NAMES and not node.keywords):
        return f"only {', '.join(sorted(CALLABLE_NAMES))} can be called"
    return None


@lru_cache(maxsize=4096)
def compile_formula(formula: str) -> CodeType:
    """Parsed once per formula string. The syntax check is the sandbox: eval's empty __builtins__ alone isn't one
    (`q.__class__.__init__.__globals__` reaches everything)."""
    try:
        tree = ast.parse(formula, mode="eval")
    except SyntaxError as error:
        raise FormulaError(f"Invalid formula '{formula}': {error.msg}") from error
    for node in ast.walk(tree):
        if problem := _syntax_problem(node):
            raise FormulaError(f"Invalid formula '{formula}': {problem}")
    if not _only_tables(tree):
        raise FormulaError(f"Invalid formula '{formula}': {TABLES_ONLY}")
    return compile(ast.fix_missing_locations(_Rewrite().visit(tree)), "<formula>", "eval")


def _only_tables(tree: ast.AST) -> bool:
    # Any other list could be repeated: `[0] * 99999999999999` fills the memory.
    tables = [node.value for node in ast.walk(tree) if isinstance(node, ast.Subscript)]
    lists = [node for node in ast.walk(tree) if isinstance(node, ast.List)]
    return all(isinstance(table, ast.List) for table in tables) and len(lists) == len(tables)


def evaluate_formula(formula: str, context: FormulaContext) -> float:
    code = compile_formula(formula)
    functions = {
        "__builtins__": {},
        "min": min,
        "max": max,
        "floor": math.floor,
        "inf": math.inf,
        "by_rank": _by_rank(context),
        "by_level": _by_level(context),
        TABLE_ENTRY: _table_entry,
        COMPARE: _compare,
    }
    try:
        result = float(eval(code, functions, FormulaNamespace(context)))
    except FormulaRecursionError:
        raise
    except FormulaError as error:
        raise FormulaError(f"{error.message} in formula '{formula}'") from error
    except NameError as error:
        raise FormulaError(f"Unknown variable in formula '{formula}': {error}") from error
    except RecursionError:
        raise FormulaRecursionError(f"Formula '{formula}' reads itself without end (a cooldown that reads `cooldown`?)") from None
    # floor(inf) is an OverflowError, floor(0 * inf) a ValueError.
    except (TypeError, ArithmeticError, ValueError, LookupError, AttributeError) as error:
        raise FormulaError(f"Invalid formula '{formula}': {type(error).__name__}: {error}") from error
    if math.isnan(result):
        raise FormulaError(f"Formula '{formula}' is not a number (NaN, e.g. 0 * inf)")
    return result
