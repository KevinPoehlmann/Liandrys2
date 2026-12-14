"""Riot's tooltips with the numbers of one build: the includes filled in, the placeholders evaluated with our own
formulas (so a tooltip shows what the simulation computes), the markup turned into styled segments."""
import html
import re
from collections.abc import Callable, Mapping
from dataclasses import replace
from types import MappingProxyType

from src.server.loader.item_builder import STAT_FIELDS
from src.server.models.enums import ActionType
from src.server.models.item import Item
from src.server.models.rune import Rune
from src.server.models.summonerspell import Summonerspell
from src.server.models.tooltip import Tooltip, TooltipSegment
from src.server.simulation.character import INVENTORY_SLOTS, RUNE_SLOTS, SUMMONER_SLOTS, Character
from src.server.simulation.exceptions import SimulationError
from src.server.simulation.formula import evaluate_formula

INCLUDE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
PLACEHOLDER = re.compile(r"@([^@<>{}\s]+)@")
# Name, Riot's decimals (@Cooldown.1@, ours round alike), a factor (@PHealingRatio*100@) and another spell's or item's
# value (@spell.FioraR:PercentMS*100@, Primal Smite's @item.1101:AvatarSlowAmount*100@).
VALUE = re.compile(r"(?:(?:spell|item)\.(\w+):)?(\w+)(?:\.\d+)?(?:\*(-?[\d.]+))?", re.IGNORECASE)
TOKEN = re.compile(r"(<[^<>]*>|%i:\w+%|@[^@<>{}\s]+@)")
TAG = re.compile(r"<\s*(/?)\s*([a-zA-Z][\w-]*)")
BLOCKS = {"section", "ul", "hr"}
# Values that only tell the game mode: Akshan W's variant 1 is Summoner's Rift, 2 is Arena ("and his partner").
GAME_VALUES = {"GameModeInteger": 1.0}
MAX_INCLUDE_DEPTH = 5
ABILITY_SLOTS = {"passive": ActionType.PASSIVE, "q": ActionType.Q, "w": ActionType.W, "e": ActionType.E,
                 "r": ActionType.R}

Resolve = Callable[[str | None, str], float | None]  # (the other spell's script name or item id or None, value name)


def render(tooltip: str, strings: Mapping[str, str], resolve: Resolve) -> Tooltip:
    return Tooltip(lines=_tidy(_lines(_expand(tooltip, strings, resolve), resolve)))


def format_value(value: float) -> str:
    digits = 0 if abs(value) >= 100 else 1 if abs(value) >= 10 else 2
    rounded = round(value, digits)
    text = f"{rounded:.{digits}f}" if rounded else "0"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _expand(text: str, strings: Mapping[str, str], resolve: Resolve, depth: int = 0) -> str:
    def include(match: re.Match) -> str:
        if depth >= MAX_INCLUDE_DEPTH:
            return ""
        key = PLACEHOLDER.sub(lambda part: _key_part(part.group(1), resolve), match.group(1)).lower()
        return _expand(_included(key, strings), strings, resolve, depth + 1)
    return INCLUDE.sub(include, text)


def _key_part(expression: str, resolve: Resolve) -> str:
    value = _value(expression, resolve)
    return "@" if value is None else format_value(value)


def _included(key: str, strings: Mapping[str, str]) -> str:
    if "@" not in key:
        return strings.get(key, "")
    # A value only the game knows picks the variant: the first one stands in (Kayn's base form, Conqueror's AD).
    prefix = key[:key.index("@")]
    return next((strings[other] for other in sorted(strings) if other.startswith(prefix)), "")


def _value(expression: str, resolve: Resolve) -> float | None:
    match = VALUE.fullmatch(expression)
    if match is None:
        return None
    script, name, factor = match.groups()
    value = resolve(script, name)
    return None if value is None else value * float(factor or 1)


def _lines(text: str, resolve: Resolve) -> list[list[TooltipSegment]]:
    lines: list[list[TooltipSegment]] = [[]]
    styles: list[str] = []
    with_values: set[int] = set()  # ids of the lines with a known value
    for token in filter(None, TOKEN.split(text)):
        style = styles[-1] if styles else None
        if token.startswith("<"):
            _tag(token, lines, styles)
        elif token.startswith("%i:"):
            lines[-1].append(TooltipSegment(icon=token[3:-1], style=style))
        elif token.startswith("@") and len(token) > 2:
            value = _value(token[1:-1], resolve)
            if value is not None:
                with_values.add(id(lines[-1]))
            lines[-1].append(TooltipSegment(text="?", style=style, unknown=True) if value is None
                             else TooltipSegment(text=format_value(value), style=style))
        else:
            lines[-1].append(TooltipSegment(text=html.unescape(token), style=style))
    return [line for line in lines if not _is_statistic(line, with_values)]


def _is_statistic(line: list[TooltipSegment], with_values: set[int]) -> bool:
    """A line whose every number only the game knows is a match statistic ("Total Healing: @f1@"); the chart shows
    what the simulation counted instead."""
    return id(line) not in with_values and any(segment.unknown for segment in line)


def _tag(token: str, lines: list[list[TooltipSegment]], styles: list[str]) -> None:
    match = TAG.match(token)
    if match is None:
        return
    closing, name = match.group(1), match.group(2)
    if name.lower() == "br":
        lines.append([])
    elif name.lower() == "li":
        if not closing:
            lines.append([TooltipSegment(text="• ")])
    elif name.lower() in BLOCKS:
        lines.extend([[], []])
    elif closing:
        if name in styles:
            del styles[len(styles) - 1 - styles[::-1].index(name):]
    elif not token.rstrip(">").endswith("/"):
        styles.append(name)


def _tidy(lines: list[list[TooltipSegment]]) -> list[list[TooltipSegment]]:
    """Merges neighbours of one style, keeps at most one empty line in a row and none at the ends."""
    tidy: list[list[TooltipSegment]] = []
    for line in lines:
        merged = _merged(line)
        if merged or (tidy and tidy[-1]):
            tidy.append(merged)
    while tidy and not tidy[-1]:
        tidy.pop()
    return tidy


def _merged(line: list[TooltipSegment]) -> list[TooltipSegment]:
    merged: list[TooltipSegment] = []
    for segment in line:
        if merged and not segment.icon and not merged[-1].icon and segment.style == merged[-1].style \
                and segment.unknown == merged[-1].unknown:
            merged[-1] = merged[-1].copy(update={"text": merged[-1].text + segment.text})
        else:
            merged.append(segment)
    if all(not segment.icon and not segment.text.strip() for segment in merged):
        return []
    merged[0] = merged[0].copy(update={"text": merged[0].text.lstrip()})
    merged[-1] = merged[-1].copy(update={"text": merged[-1].text.rstrip()})
    return merged


class TooltipValues:
    """The character's named values for a tooltip: a slot without points reads as rank 1 (the game's tooltip shows
    rank 1 before the first point), and one object may be shown in a slot of its own though it isn't in the build
    (an item in the shop)."""

    def __init__(self, character: Character, own_slot: ActionType | None = None,
                 own_values: Mapping[str, str] | None = None) -> None:
        self.character = character
        self.own_slot = own_slot
        self.own_values = own_values

    def named_values(self, slot: ActionType) -> Mapping[str, str]:
        if slot == self.own_slot and self.own_values is not None:
            return self.own_values
        return self.character.named_values(slot)

    def get_rank(self, slot: ActionType) -> int:
        if slot == self.own_slot:
            return 1
        return max(self.character.get_rank(slot), min(1, self.character.get_max_rank(slot)))

    def get_max_rank(self, slot: ActionType) -> int:
        return 0 if slot == self.own_slot else self.character.get_max_rank(slot)

    def slot_with(self, name: str) -> ActionType | None:
        """The one slot that has this value: a cross-reference names a spell, our values know only slots."""
        slots = [slot for slot in self.character.slot_values if name in self.named_values(slot)]
        return slots[0] if len(slots) == 1 else None


def resolver(character: Character, target: Character | None, slot: ActionType, values: TooltipValues,
             extra: Mapping[str, float] = MappingProxyType({})) -> Resolve:
    def resolve(script: str | None, name: str) -> float | None:
        if name in extra or name in GAME_VALUES:
            return extra.get(name, GAME_VALUES.get(name))
        home = slot if script is None or name in values.named_values(slot) else values.slot_with(name)
        if home is None:
            return None
        context = replace(character.formula_context(home, target), values=values, rank=values.get_rank(home),
                          max_rank=values.get_max_rank(home))
        try:
            return evaluate_formula(name, context)
        except SimulationError:
            return None
    return resolve


def ability_tooltips(character: Character, target: Character | None) -> dict[str, Tooltip]:
    values = TooltipValues(character)
    slots = ABILITY_SLOTS | character.extra_slots
    containers = {key: character.passive if slot == ActionType.PASSIVE else character.ability_dict[slot][0]
                  for key, slot in slots.items() if slot == ActionType.PASSIVE or slot in character.ability_dict}
    return {key: render(container.tooltip, container.tooltip_strings, resolver(character, target, slots[key], values))
            for key, container in containers.items() if container.tooltip}


def item_tooltip(character: Character, target: Character | None, item: Item) -> Tooltip:
    slot = INVENTORY_SLOTS[0]
    stats = {name.removeprefix("m"): item.stats[stat] for name, stat in STAT_FIELDS.items() if stat in item.stats}
    return render(item.tooltip, item.tooltip_strings,
                  resolver(character, target, slot, TooltipValues(character, slot, item.values), stats))


def rune_tooltip(character: Character, target: Character | None, rune: Rune) -> Tooltip:
    slot = RUNE_SLOTS[0]
    passive = rune.passive
    return render(passive.tooltip, passive.tooltip_strings,
                  resolver(character, target, slot, TooltipValues(character, slot, passive.values)))


def summonerspell_tooltip(character: Character, target: Character | None, spell: Summonerspell) -> Tooltip:
    slot = SUMMONER_SLOTS[0]
    ability = spell.ability
    return render(ability.tooltip, ability.tooltip_strings,
                  resolver(character, target, slot, TooltipValues(character, slot, ability.values)))
