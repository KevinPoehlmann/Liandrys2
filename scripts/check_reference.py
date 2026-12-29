"""Pre-check of the reference set (test group + pilot + Smite) before the owner's review in the UI.

Per object it prints:
- the validation state of every container,
- literal numbers in formulas that no `assumptions` line mentions (unsourced numbers),
- simulation runs (champions alone against the target dummy; items, runes and summoner spells on a carrier against a
  champion who fights back), each without items and with a stat build, with errors and warnings,
- per origin the simulated hits (damage before resistances, heals with overheal, shield sizes from the stat
  timeline) next to the numbers of its tooltip for the same build. "ok*" found the number in another tooltip of the
  champion (an extra ability's hit carries its slot's origin), "CHECK" in none.

A CHECK is harmless when the tooltip can't hold the number: a hit split into the attack and its bonus (Garen Q,
Darius W), percentages of health (Vayne W, Liandry's, BotRK, Conqueror's heal), values per second (Tibbers' aura),
the nearest enemy's bonus (Garen E), the state during a combo (missing health, own buffs: Riven R, Takedown) or a
value only the game knows (`?` in the tooltip: Press the Attack). Everything else is a lead.
"no damage or heal" is harmless when the runs never meet the object's condition (an execute's threshold).

A match only says the formula agrees with Riot's data. Timings, interactions and hidden mechanics still need the
Practice Tool. Needs both APIs (`docker compose up`):

    backend/.venv/Scripts/python scripts/check_reference.py [--only Veigar] [--patch 16.24.1] > check.txt
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".claude" / "skills" / "draft"))
import draft  # noqa: E402

ADMIN = "http://localhost:5001"
USER = "http://localhost:5000"

REFERENCE_SET = {
    "champion": ["Veigar", "Annie", "Darius", "Vayne", "Riven", "Vladimir", "Urgot", "Nidalee",
                 "Garen", "Ahri", "Jinx", "Lux", "Aphelios", "Sylas"],
    "item": ["Sheen", "Thornmail", "Blade of The Ruined King", "The Collector", "Hextech Gunblade",
             "Liandry's Torment", "Lich Bane", "Zhonya's Hourglass", "Banshee's Veil"],
    "rune": ["Conqueror", "Electrocute", "Press the Attack", "Dark Harvest", "Arcane Comet", "Bone Plating"],
    "summonerspell": ["Ignite", "Cleanse", "Exhaust", "Heal", "Barrier", "Smite", "Unleashed Smite", "Primal Smite"],
}
AP_CARRIER, AD_CARRIER, OPPONENT = "Lux", "Garen", "Darius"
AP_OBJECTS = {"Liandry's Torment", "Lich Bane", "Zhonya's Hourglass", "Banshee's Veil", "Hextech Gunblade",
              "Electrocute", "Dark Harvest", "Arcane Comet", "Ignite"}
STAT_ITEMS = ["B. F. Sword", "Needlessly Large Rod", "Giant's Belt"]  # AD, AP and health without passives
UNIT_FACTORS = {0, 1, 100, 0.01}
SLOTS = ("q", "w", "e", "r")
ORIGIN_KINDS = {"item": "item", "rune": "rune", "summonerspell": "summoner"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", help="one object's name")
    parser.add_argument("--patch", help="default: the live patch")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    patch = args.patch or draft.live_patch(ADMIN)
    context = Context(patch)
    print(f"Reference set check on {patch}\n")
    for type_, names in REFERENCE_SET.items():
        for name in names:
            if not args.only or args.only.casefold() == name.casefold():
                for document in context.documents(type_, name):
                    print("\n".join(check_object(context, type_, document)) + "\n")


class Context:
    """The patch's listings and the fixed documents every run needs, fetched once."""

    def __init__(self, patch: str):
        self.patch = patch
        self.listings = {type_: draft.request(ADMIN, "GET", f"/{type_}/all/{patch}") for type_ in REFERENCE_SET}
        self.stat_items = [self.listed("item", name)["_id"] for name in STAT_ITEMS]
        self.carriers = {name: self.champion(name) for name in (AP_CARRIER, AD_CARRIER, OPPONENT)}
        self.cached_tooltips = {}

    def listed(self, type_: str, name: str) -> dict:
        return next(entry for entry in self.listings[type_] if entry["name"].casefold() == name.casefold())

    def documents(self, type_: str, name: str) -> list[dict]:
        """All of a name: the three Primal Smites share theirs."""
        found = [entry for entry in self.listings[type_] if entry["name"].casefold() == name.casefold()]
        if not found:
            print(f"{type_} {name}: not in {self.patch}\n")
        return [draft.request(ADMIN, "GET", f"/{type_}/{entry['_id']}") for entry in found]

    def champion(self, name: str) -> dict:
        return draft.request(ADMIN, "GET", f"/champion/{self.listed('champion', name)['_id']}")

    def tooltips(self, request: dict) -> dict:
        """Blue's tooltips depend only on the builds, and each call renders every item, rune and summoner spell."""
        builds = {"blue": request["blue"], "red": request["red"], "allow_drafts": True}
        key = json.dumps(builds, sort_keys=True)
        if key not in self.cached_tooltips:
            self.cached_tooltips[key] = draft.request(USER, "POST", "/simulation/tooltips",
                                                      builds | {"actor": "blue", "patch": self.patch})
        return self.cached_tooltips[key]


# ---- one object ----

def check_object(context: Context, type_: str, document: dict) -> list[str]:
    title = document["name"] + (f" (pet {document['pet']})" if document.get("pet") else "")
    lines = [f"=== {type_} {title}"]
    for key, container in draft.containers(type_, document).items():
        lines.append(f"  {key:12} {container_state(type_, key, container)}")
        lines += [f"      unsourced {literal}" for literal in unsourced_literals(container)]
    seen = set()  # origins a single-ability run compared already; the full run's stacks and buffs only blur them
    for label, request, main in runs(context, type_, document):
        report = run_report(context, label, request, main, document["name"] if type_ != "champion" else None, seen)
        if type_ != "champion" and has_direct_effect(document) and not any(document["name"] in line for line in report):
            report.append("     CHECK      no damage or heal, though its rules have one")
        lines += report
    return lines


def has_direct_effect(document: dict) -> bool:
    return any(f'"type_": "{kind}"' in json.dumps(document) for kind in ("Damage", "Heal"))


def container_state(type_: str, key: str, container: dict) -> str:
    if "stages" in container and not container["stages"] and not (type_ == "champion" and key == "passive"):
        return "not entered"
    return "validated" if container.get("validated") else "UNVALIDATED"


def unsourced_literals(container: dict) -> list[str]:
    hand_made = {field: container.get(field) for field in ("stages", "rules", "buffs", "stats", "inputs", "pets")
                 if container.get(field)}
    sources = " ".join(container.get("assumptions") or [])
    mentioned = set(re.findall(r"\d+(?:\.\d+)?", sources))
    return [literal for literal in draft.literals(hand_made)
            if any(number not in mentioned for number in numbers_of(literal))]


def numbers_of(literal: str) -> list[str]:
    formula = literal.split(": ", 1)[-1]
    return [number for number in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", formula) if float(number) not in UNIT_FACTORS]


# ---- runs ----

def runs(context: Context, type_: str, document: dict) -> list[tuple[str, dict, tuple | None]]:
    """(label, request, the origin whose tooltip the run's shields are compared with)"""
    if type_ == "champion":
        return champion_runs(context, document)
    return carrier_runs(context, type_, document)


def champion_runs(context: Context, champion: dict) -> list[tuple[str, dict, tuple | None]]:
    entered = [slot for slot in SLOTS if champion[slot].get("stages")]
    passes = 2 if champion.get("extra_abilities") else 1  # the second pass casts the swapped-in abilities
    full = [action("ba")] + [a for _ in range(passes) for slot in entered for a in presses(champion, slot) + [action("ba")]]
    combos = [(slot.upper(), presses(champion, slot), ("ability", slot.upper())) for slot in entered]
    combos += [("BA", [action("ba")], None), ("full", full, None)]
    blue = champion_setup(champion)
    return [(f"{label} {build}", fight(blue | {"items": items}, dummy(), combo), main)
            for build, items in builds(context, []) for label, combo, main in combos]


def carrier_runs(context: Context, type_: str, document: dict) -> list[tuple[str, dict, tuple | None]]:
    carrier = context.carriers[AP_CARRIER if document["name"] in AP_OBJECTS else AD_CARRIER]
    blue, active = champion_setup(carrier), None
    if type_ == "item":
        blue["items"], active = [document["_id"]], "i1" if document.get("active") else None
    elif type_ == "rune":
        blue["runes"] = [document["_id"]]
    else:
        blue |= smite_setup(context, document)
        blue["summonerspells"], active = [document["_id"]], "s1"
    combo = ([action(active)] if active else []) + carrier_combo(carrier)
    red = champion_setup(context.carriers[OPPONENT])
    answer = [action("ba", "red", "blue")] * 3 + [action("q", "red", "blue"), action("ba", "red", "blue")]
    main = (ORIGIN_KINDS[type_], document["name"])
    return [(f"{carrier['name']} vs {OPPONENT} {build}", fight(blue | {"items": items}, red, combo + answer), main)
            for build, items in builds(context, blue.get("items", []))]


def builds(context: Context, items: list[str]) -> list[tuple[str, list[str]]]:
    return [("bare", items), ("stats", items + context.stat_items)]


def carrier_combo(carrier: dict) -> list[dict]:
    combo = [action("ba")]
    for slot in SLOTS:
        combo += presses(carrier, slot) + [action("ba")]
    return combo


def smite_setup(context: Context, spell: dict) -> dict:
    """Primal Smite comes with its pet's jungle reward, Unleashed Smite needs a pet in the items."""
    if spell.get("pet"):
        reward = next(item for item in context.listings["item"] if item.get("role") == "jungle"
                      and item.get("pet") == spell["pet"])
        return {"role_quest": reward["_id"]}
    if spell.get("upgrade_of"):
        pet = next(item for item in context.listings["item"] if item.get("item_id") == "1101")
        return {"items": [pet["_id"]]}
    return {}


def presses(champion: dict, slot: str) -> list[dict]:
    return [action(slot)] * max(1, len(champion[slot].get("stages") or []))


def action(slot: str, actor: str = "blue", target: str = "red") -> dict:
    return {"actor": actor, "target": target, "action_type": slot} | ({"crit": False} if slot == "ba" else {})


def champion_setup(champion: dict, level: int = 18) -> dict:
    return {"champion_id": champion["_id"], "level": level, "ability_points": ability_points(champion, level)}


def ability_points(champion: dict, level: int) -> dict[str, int]:
    """R first, then Q, W, E, as far as the level's points go; free ranks (Nidalee R) cost none."""
    points, budget = {}, level
    for slot in ("r", "q", "w", "e"):
        ability = champion[slot]
        free = sum(1 for free_level in ability.get("free_rank_levels", []) if free_level <= level)
        learnable = sum(1 for needed in ability.get("rank_levels", []) if needed <= level)
        points[slot] = max(free, min(ability.get("maxrank", 0), learnable, free + budget))
        budget -= points[slot] - free
    return points


def dummy() -> dict:
    return {"dummy": {}, "level": 1, "ability_points": {slot: 0 for slot in SLOTS}}


def fight(blue: dict, red: dict, combo: list[dict]) -> dict:
    return {"blue": blue, "red": red, "combo": combo, "allow_drafts": True}


# ---- report ----

def run_report(context: Context, label: str, request: dict, main: tuple | None, object_name: str | None,
               seen: set) -> list[str]:
    lines = [f"  -- {label}"]
    try:
        result = draft.request(USER, "POST", "/simulation/v1", request)
        tooltips = context.tooltips(request)
    except draft.ApiError as error:
        return lines + [f"     ERROR {error}"]
    lines += [f"     warning {w['origin']['name']}: {w['message']}" for w in result["warnings"]]
    full = label.startswith("full")
    for origin, hits in blue_hits(result).items():
        if (object_name is None or origin[1] == object_name) and not (full and (origin, label.split(" ", 1)[1]) in seen):
            seen.add((origin, label.split(" ", 1)[1]))
            others = all_ability_numbers(tooltips) if origin[0] in ("ability", "passive") else []
            lines.append(compare(origin, hits, tooltip_numbers(context, tooltips, origin), others))
    if rises := own_shields(result, tooltips, main):
        numbers = tooltip_numbers(context, tooltips, main) if main else None
        lines.append(verdict_line("shields", f"blue's shield rises {short(rises)}", rises, numbers))
    return lines


def own_shields(result: dict, tooltips: dict, main: tuple | None) -> list[float]:
    """On a carrier, the shields its abilities explain (Garen W, Lux W) aren't the object's."""
    rises = shield_rises(result)
    if main and main[0] not in ("ability", "passive"):
        carrier = all_ability_numbers(tooltips)
        rises = [rise for rise in rises if not any_match([rise], carrier)]
    return rises


def shield_rises(result: dict) -> list[float]:
    """Shield results are the damage a shield absorbed, so its size comes from the stat timeline."""
    rises, before = [], 0.0
    for snapshot in result["stats"]:
        if snapshot["actor"] == "blue":
            if snapshot["shield"] - before > 0.5:
                rises.append(round(snapshot["shield"] - before, 1))
            before = snapshot["shield"]
    return sorted(set(rises))


def blue_hits(result: dict) -> dict[tuple, list[tuple[str, int, float]]]:
    """(kind, name, buff) → (effect, cast, value) of blue and its pets; damage before resistances."""
    hits = defaultdict(list)
    for event in result["effect_list"]:
        for effect in event["result"]:
            value = measured_value(effect)
            if effect["actor"].startswith("blue") and effect.get("origin") and value is not None:
                origin = effect["origin"]
                hits[(origin["kind"], origin["name"], origin.get("buff"))].append(
                    (effect["type_"], effect.get("cast"), value))
    return hits


def measured_value(effect: dict) -> float | None:
    kind = effect["type_"]
    if kind == "Damage":
        return effect["raw"]
    if kind == "Heal":
        return effect["value"] + effect["overheal"]
    return None


def tooltip_numbers(context: Context, tooltips: dict, origin: tuple) -> list[float] | None:
    kind, name = origin[0], origin[1]
    if kind in ("ability", "passive"):
        ability = tooltips["abilities"].get(name, tooltips["abilities"].get(name.lower()))
        found = [ability] if ability is not None else []
    else:
        type_ = {"item": "item", "rune": "rune", "summoner": "summonerspell"}.get(kind)
        ids = [entry["_id"] for entry in context.listings.get(type_, []) if entry["name"] == name]
        group = {"item": "items", "rune": "runes", "summonerspell": "summonerspells"}.get(type_)
        # The three Primal Smites share their name, and an origin has no id
        found = [tooltips[group][id_] for id_ in ids if id_ in tooltips.get(group, {})]
    if not found:
        return None
    text = " ".join(segment["text"] for tooltip in found for line in tooltip["lines"] for segment in line)
    return [float(number) for number in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))]


def all_ability_numbers(tooltips: dict) -> list[float]:
    return [number for key in tooltips["abilities"] for number in tooltip_numbers(None, tooltips, ("ability", key))]


def compare(origin: tuple, hits: list[tuple[str, int, float]], numbers: list[float] | None,
            others: list[float]) -> str:
    name = origin[1] + (f" / {origin[2]}" if origin[2] else "")
    per_effect = defaultdict(list)
    for effect, cast, value in hits:
        per_effect[effect].append((cast, value))
    parts, candidates = [], []
    for effect, values in per_effect.items():
        singles = sorted({round(value, 1) for _, value in values})
        per_cast = defaultdict(float)
        for cast, value in values:
            per_cast[cast] += value
        sums = sorted({round(total, 1) for total in per_cast.values()})
        candidates += singles + sums
        parts.append(f"{effect} {len(values)}x {short(singles)}" + (f" per cast {short(sums)}" if sums != singles else ""))
    return verdict_line(name, "; ".join(parts), candidates, numbers, others)


def verdict_line(name: str, simulated: str, candidates: list[float], numbers: list[float] | None,
                 others: list[float] = ()) -> str:
    """ok*: the number is in another tooltip of the champion (an extra ability's hit carries its slot's origin)."""
    if numbers is None and not others:
        return f"     {'no tooltip':10} {name}: {simulated}"
    if any_match(candidates, numbers or []):
        verdict = "ok"
    else:
        verdict = "ok*" if any_match(candidates, others) else "CHECK"
    shown = f" | tooltip {short(sorted(set(numbers)))}" if numbers else ""
    return f"     {verdict:10} {name}: {simulated}{shown}"


def any_match(candidates: list[float], numbers: list[float]) -> bool:
    return any(matches(value, number) for value in candidates for number in numbers)


def matches(value: float, number: float) -> bool:
    """Tooltips round to whole numbers; below 10 a rounding margin would match almost anything."""
    return value > 0 and abs(value - number) <= max(0.01 * number, 0.6 if number >= 10 else 0.05)


def short(values: list[float], limit: int = 6) -> str:
    text = ", ".join(f"{value:g}" for value in values[:limit])
    return text + (", …" if len(values) > limit else "")


if __name__ == "__main__":
    main()
