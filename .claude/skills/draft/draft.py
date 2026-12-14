"""Client for AI drafts against the admin API (:5001). Standard library only.

    python draft.py brief <type> <name> [container]    compact drafting view
    python draft.py show <type> <name> [field]          stored hand-made JSON (also for examples)
    python draft.py put <type> <name> <file.json> [--force]
    python draft.py format <type>                       field reference from the editor schema

<type>: champion | item | rune | summonerspell. Options: --patch 16.23.1, --api http://localhost:5001.
"""
import argparse
import ast
import json
import re
import sys
import urllib.error
import urllib.request

TYPES = ("champion", "item", "rune", "summonerspell")
LOADER_FIELDS = {"values", "tooltip", "raw_stats", "changes", "image"}
# Texts and the classification line already carry these.
SKIPPED_WIKI_FIELDS = re.compile(r"^(description|leveling|notes|blurb|icon|champion|skill|disp_name|yvideo|targeting|"
                                 r"affects|damagetype|spellshield|spelleffects|projectile|grounded|knockdown|"
                                 r"callforhelp|cast_time|cdstart|flavorsound)\d*$")
RECORD_FIELDS = ("mSpellTags", "missileSpeed", "castRange", "castRadius", "mLineWidth", "mCantCancelWhileChanneling")
INSTANT_CAST = 0x4  # as in champion_builder.cdragon_cast_time (decisions "CDragon timing fields")
NOISY_WIKI_DATA = {"nickname", "modes", "menu", "recipe", "buy", "tier", "type", "id", "effects", "stats"}
EDITOR = "http://localhost:5174"
# Unit factors (percent to fraction) never go stale with a patch.
ALLOWED_LITERALS = {0, 1, 100, 0.01}
NOT_FORMULAS = {"name", "assumptions", "description", "type_", "trigger", "key", "spell", "icon", "buff",
                "pet", "character", "outcome", "outcomes", "for_each", "dmg_type", "dmg_sub_type", "stat",
                "mode", "target", "actor", "comparison", "resource", "cost_resource", "cooldown_from"}


class ApiError(Exception):
    pass


def request(api: str, method: str, path: str, body=None, headers: dict | None = None):
    return tagged_request(api, method, path, body, headers)[0]


def tagged_request(api: str, method: str, path: str, body=None, headers: dict | None = None) -> tuple:
    """The answer and its ETag."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(api + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} | (headers or {}))
    try:
        with urllib.request.urlopen(req) as res:
            return json.load(res), res.headers.get("ETag")
    except urllib.error.HTTPError as error:
        raise ApiError(f"{method} {path}: {error.code} {readable_error(error.read())}") from None
    except urllib.error.URLError as error:
        raise ApiError(f"{api} not reachable ({error.reason}); is `docker compose up` running?") from None


def readable_error(body: bytes) -> str:
    try:
        detail = json.loads(body).get("detail", body.decode())
    except (ValueError, AttributeError):
        return body.decode(errors="replace")[:2000]
    if isinstance(detail, list):
        return "\n".join(f"  {'.'.join(str(p) for p in d.get('loc', []))}: {d.get('msg')}" for d in detail)
    return str(detail)


def live_patch(api: str) -> str:
    return next(p["patch"] for p in request(api, "GET", "/patch/all") if not p.get("preview"))


def find_document(api: str, type_: str, name: str, patch: str) -> dict:
    listing = request(api, "GET", f"/{type_}/all/{patch}")
    matches = [d for d in listing if name.casefold() in (d["name"].casefold(), str(d.get("key", "")).casefold())]
    if not matches:
        close = [d["name"] for d in listing if name.casefold() in d["name"].casefold()]
        raise ApiError(f"no {type_} named {name!r} in {patch}" + (f"; did you mean {close}?" if close else ""))
    if len(matches) > 1:
        raise ApiError(f"{len(matches)} {type_}s named {name!r} in {patch}: {[m['_id'] for m in matches]}")
    return request(api, "GET", f"/{type_}/{matches[0]['_id']}")


# ---- containers ----

def containers(type_: str, document: dict) -> dict[str, dict]:
    """Every hand-entered container by the name `brief` shows, with the raw route's key for it."""
    if type_ == "champion":
        found = {slot: document[slot] for slot in ("passive", "q", "w", "e", "r")}
        found |= {f"x{i}": extra for i, extra in enumerate(document.get("extra_abilities", []), 1)}
        return found
    if type_ == "item":
        found = {"active": document["active"]} if document.get("active") else {}
        return found | {f"passives[{i}]": p for i, p in enumerate(document.get("passives", []))}
    if type_ == "rune":
        return {"passive": document["passive"]}
    return {"ability": document["ability"]}


def raw_key(type_: str, name: str, container: dict) -> str:
    if name.startswith("x"):
        return container["key"]
    if type_ == "item" and name.startswith("passives"):
        return "item"
    return name


# ---- brief ----

def brief(api: str, type_: str, document: dict, only: str | None) -> str:
    raw = request(api, "GET", f"/admin/{type_}/{document['_id']}/raw")
    lines = [header(type_, document)]
    if type_ == "item":
        lines += item_level(document, raw.get("item"))
    for name, container in containers(type_, document).items():
        if only and name != only:
            continue
        shared_raw = type_ == "item" and raw_key(type_, name, container) == "item"
        lines += container_brief(name, container, None if shared_raw else raw.get(raw_key(type_, name, container)))
    return "\n".join(lines)


def header(type_: str, document: dict) -> str:
    facts = [f"# {type_} {document['name']} ({document['patch']}, id {document['_id']})"]
    if type_ == "champion":
        facts.append(f"range {document['range_type']} · resource {document['resource_type']} · "
                     f"adaptive {document['adaptive_type']} · attackrange {document['attackrange']} · "
                     f"missile_speed {document['missile_speed']}")
        facts.append(f"icons: {sorted(document.get('icons', {}))} · pet records: {sorted(document.get('pet_records', {}))}")
        facts += missiles(document.get("missiles", {}))
    if type_ == "item":
        facts.append(f"stats (loader): {document.get('stats')} · limitations: {document.get('limitations') or '-'}")
    if type_ == "rune":
        facts.append(f"tree {document['tree']} row {document['row']}")
    return "\n".join(facts)


def missiles(found: dict) -> list[str]:
    """The champion's CDragon missiles for a rule's `missile`; unsimulated kinds show their raw numbers."""
    if not found:
        return ["missiles: none"]
    lines = ["missiles (a rule's `missile`; range, width in units):"]
    for name, missile in sorted(found.items()):
        movement = missile["movement"]
        if movement == "FixedTimeMovement":
            flight = f"fixed {missile['travel_time']:g} s"
        elif movement == "FixedSpeedMovement":
            flight = f"{missile['speed']:g}/s"
        elif movement == "AcceleratingMovement":
            limit = missile["min_speed"] if missile["acceleration"] < 0 else missile["max_speed"]
            flight = f"{missile['speed']:g} -> {limit:g}/s at {missile['acceleration']:g}/s²"
        else:
            flight = f"{movement}, not simulated {missile.get('other', {})}"
        lines.append(f"  - {name}: {flight} · range {missile['range']:g} · width {missile['width']:g}")
    return lines


def item_level(document: dict, raw: dict | None) -> list[str]:
    lines = ["", "## item (values and tooltip shared by the active and the passives; bare names in their formulas)"]
    lines += named_values(document.get("values", {}))
    lines += tooltip(document.get("tooltip", ""))
    return lines + raw_brief(raw)


def container_brief(name: str, container: dict, raw: dict | None) -> list[str]:
    title = container.get("name", "")
    rank = f" maxrank {container['maxrank']}" if "maxrank" in container else ""
    extra = f" key {container['key']} rank_from {container.get('rank_from')} spell {container.get('spell')}" \
        if "key" in container else ""
    lines = ["", f"## {name}: {title}{rank}{extra}", entered(container), scalars(container)]
    lines += named_values(container.get("values", {}))
    lines += tooltip(container.get("tooltip", ""))
    return lines + raw_brief(raw)


def entered(container: dict) -> str:
    counts = {key: len(container.get(key) or []) for key in ("stages", "rules", "buffs", "stats", "inputs", "pets")}
    present = ", ".join(f"{n} {key}" for key, n in counts.items() if n)
    flag = "VALIDATED (do not overwrite)" if container.get("validated") else "not validated"
    return f"entered: {present or 'nothing'} · {flag}"


def scalars(container: dict) -> str:
    skipped = LOADER_FIELDS | {"name", "validated", "maxrank", "key", "rank_from", "spell", "assumptions"}
    pairs = [f"{k}={v}" for k, v in container.items() if k not in skipped and not isinstance(v, (list, dict))]
    return "fields: " + " · ".join(pairs)


def named_values(values: dict) -> list[str]:
    if not values:
        return ["named values: none"]
    return ["named values:"] + [f"  {name} = {formula}" for name, formula in values.items()]


def tooltip(text: str) -> list[str]:
    text = re.sub(r"%i:\w+%\s*", "", text)
    text = re.sub(r"<br\s*/?>|</?(section|li)>", "\n", text)
    text = re.sub(r"</?(font|flavorText)[^>]*>", "", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return ["tooltip:"] + [f"  {line}" for line in text.splitlines()] if text else ["tooltip: none"]


def raw_brief(raw: dict | None) -> list[str]:
    if not raw:
        return []
    lines = []
    if raw.get("texts"):
        lines.append("wiki texts:")
        for entry in raw["texts"]:
            body = entry["text"].replace("\n", "\n    ")
            lines.append(f"  [{entry['label']}] {body}")
    lines += wiki_fields(raw.get("wiki") or [])
    lines += wiki_data(raw.get("wiki_data") or {})
    lines += record_fields(raw.get("record") or {})
    return lines


def wiki_fields(templates: list[dict]) -> list[str]:
    lines = []
    for template in templates:
        fields = re.findall(r"^\|[ \t]*([\w ]+?)[ \t]*=[ \t]*(.*)$", template.get("text", ""), re.MULTILINE)
        shown = [f"{key}={value.strip()}" for key, value in fields
                 if value.strip() and not SKIPPED_WIKI_FIELDS.match(key.replace(" ", "_"))]
        if shown:
            lines.append(f"wiki fields ({template.get('title')}): " + " · ".join(shown))
    return lines


def wiki_data(data: dict) -> list[str]:
    rest = {k: v for k, v in data.items() if k not in NOISY_WIKI_DATA}
    return [f"wiki data: {json.dumps(rest, ensure_ascii=False)[:1500]}"] if rest else []


def record_fields(record: dict) -> list[str]:
    spell = record.get("mSpell") or {}
    picked = {key: spell[key] for key in RECORD_FIELDS if key in spell}
    if record.get("mScriptName"):
        picked = {"script": record["mScriptName"]} | picked
    if spell:
        picked["cast_time"] = cast_time_note(spell)
    return [f"cdragon: {json.dumps(picked)}"] if picked else []


def cast_time_note(spell: dict) -> str:
    if spell.get("flags", 0) & INSTANT_CAST:
        return "instant: no lock of its own; a lock, if any, is a second spell the script casts (wiki or measure)"
    if "mCastTime" in spell:
        return f"{spell['mCastTime']:.4g} lock (mCastTime)"
    return f"{max(spell.get('spellCastTime', 0.5), 0):.4g} lock (spellCastTime)"


# ---- show ----

def show(type_: str, document: dict, field: str | None) -> str:
    value = document.get(field) if field else document
    if field and field not in document:
        raise ApiError(f"{type_} has no field {field!r}; fields: {sorted(document)}")
    return json.dumps(hand_made(value), indent=1, ensure_ascii=False)


def hand_made(value):
    if isinstance(value, dict):
        return {k: hand_made(v) for k, v in value.items() if k not in LOADER_FIELDS and v not in (None, [], {})}
    if isinstance(value, list):
        return [hand_made(v) for v in value]
    return value


# ---- format ----

UNSHOWN_DEFINITIONS = {"Image", "Change", "ChangeSource", "PetRecord"}


def format_reference(api: str, type_: str) -> str:
    schema = request(api, "GET", f"/admin/{type_}/schema")
    definitions = schema["definitions"]
    lines = [f"# {schema['title']}", object_line(schema)]
    for name, definition in definitions.items():
        if name in UNSHOWN_DEFINITIONS or name.endswith("Action"):
            continue
        if "enum" in definition:
            lines.append(f"{name}: " + " | ".join(str(v) for v in definition["enum"]))
        elif name.endswith("Props"):
            lines.append(f"action {name.removesuffix('Props')} props: {object_line(definition)}")
        else:
            lines.append(f"{name}: {object_line(definition)}")
    return "\n".join(lines)


def object_line(definition: dict) -> str:
    fields = []
    for field, prop in definition.get("properties", {}).items():
        if prop.get("readOnly"):
            continue
        default = f" = {json.dumps(prop['default'])}" if "default" in prop else ""
        note = f"  ({prop['description']})" if len(prop.get("description", "")) < 160 and prop.get("description") else ""
        fields.append(f"{field}: {type_name(prop)}{default}{note}")
    return " · ".join(fields) if fields else "(no fields)"


def type_name(prop: dict) -> str:
    optional = "?" if prop.get("nullable") else ""
    if "$ref" in prop:
        return prop["$ref"].rsplit("/", 1)[1] + optional
    if "allOf" in prop:
        return type_name(prop["allOf"][0]) + optional
    if "oneOf" in prop or "anyOf" in prop:
        return "Action" if "discriminator" in prop else " | ".join(type_name(p) for p in prop.get("anyOf", prop.get("oneOf")))
    if prop.get("type") == "array":
        return f"[{type_name(prop.get('items', {}))}]{optional}"
    if prop.get("type") == "object":
        key = type_name(prop["propertyNames"]) if "propertyNames" in prop else "str"
        return f"{{{key}: {type_name(prop.get('additionalProperties', {}))}}}{optional}"
    return (prop.get("format") or prop.get("type", "any")) + optional


# ---- put ----

def put(api: str, type_: str, document: dict, patch_file: str, force: bool) -> str:
    with open(patch_file, encoding="utf-8") as file:
        draft = json.load(file)
    # Read right before the PUT: the merge starts from the newest save, and the tag proves it (else 412).
    document, tag = tagged_request(api, "GET", f"/{type_}/{document['_id']}")
    unknown = [field for field in draft if field not in document]
    if unknown:
        raise ApiError(f"unknown fields {unknown}; a draft file maps top-level fields, e.g. {{\"q\": {{...}}}}")
    protected = validated_parts(document, draft)
    if protected and not force:
        raise ApiError(f"refused: {protected} are validated by a human; pass --force only if asked to")
    merged = dict(document) | {field: merge(document[field], value) for field, value in draft.items()}
    saved = request(api, "PUT", f"/admin/{type_}/", merged, headers={"If-Match": tag})
    return report(saved, literals(draft)) + f"\nreview: {EDITOR}/#/{type_}/{document['_id']}"


def validated_parts(document: dict, draft: dict) -> list[str]:
    found = []
    for field, value in draft.items():
        stored = document[field]
        if isinstance(stored, dict) and stored.get("validated"):
            found.append(field)
        if isinstance(stored, list) and isinstance(value, list):
            found += [f"{field}[{i}]" for i, entry in enumerate(stored)
                      if isinstance(entry, dict) and entry.get("validated") and i < len(value)]
    return found


def merge(stored, sent):
    """Dicts are merged one level deep (loader fields stay); a list is the new list, entries matched to stored
    ones by `key` or `name` so their loader fields stay. Every container a draft touches ends unvalidated."""
    if isinstance(stored, dict) and isinstance(sent, dict):
        return stored | sent | ({"validated": False} if "validated" in stored else {})
    if isinstance(stored, list) and isinstance(sent, list):
        return [merge(matching(stored, entry), entry) if isinstance(entry, dict) else entry for entry in sent]
    return sent


def matching(stored: list, entry: dict) -> dict:
    for identity in ("key", "name"):
        if identity in entry:
            found = [s for s in stored if isinstance(s, dict) and s.get(identity) == entry[identity]]
            if found:
                return found[0]
    return {}


def literals(value, path: str = "") -> list[str]:
    """Numbers written into formulas. A draft takes numbers from the named values; every literal here needs
    an `assumptions` line saying where it comes from."""
    if isinstance(value, dict):
        return [hit for k, v in value.items() if k not in NOT_FORMULAS for hit in literals(v, f"{path}.{k}")]
    if isinstance(value, list):
        return [hit for i, v in enumerate(value) for hit in literals(v, f"{path}[{i}]")]
    if not isinstance(value, str):
        return []
    try:
        tree = ast.parse(value, mode="eval")
    except SyntaxError:
        return []
    numbers = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, (int, float))]
    odd = [n for n in numbers if n not in ALLOWED_LITERALS]
    return [f"{path.lstrip('.')}: {value!r}"] if odd else []


def report(saved: dict, found_literals: list[str]) -> str:
    lines = ["saved (not validated)."]
    warnings = saved.get("warnings") or []
    lines += ["warnings:"] + [f"  {w}" for w in warnings] if warnings else ["no warnings."]
    if found_literals:
        lines += ["literal numbers (each needs an assumptions line with its source):"]
        lines += [f"  {hit}" for hit in found_literals]
    return "\n".join(lines)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("brief", "show", "put", "format"))
    parser.add_argument("type", choices=TYPES)
    parser.add_argument("name", nargs="?")
    parser.add_argument("arg", nargs="?", help="brief: container · show: field · put: draft file")
    parser.add_argument("--patch")
    parser.add_argument("--api", default="http://localhost:5001")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "format":
            print(format_reference(args.api, args.type))
            return
        if not args.name:
            raise ApiError(f"{args.command} needs a name")
        document = find_document(args.api, args.type, args.name, args.patch or live_patch(args.api))
        if args.command == "brief":
            print(brief(args.api, args.type, document, args.arg))
        elif args.command == "show":
            print(show(args.type, document, args.arg))
        else:
            if not args.arg:
                raise ApiError("put needs a draft file")
            print(put(args.api, args.type, document, args.arg, args.force))
    except ApiError as error:
        sys.exit(f"error: {error}")


if __name__ == "__main__":
    main()
