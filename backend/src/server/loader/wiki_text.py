"""The wiki's descriptions and notes as readable text for the editor and the AI drafts. Unlike `wikitext_to_text`
(right for one patch note line) the lines and bullet points stay, because an ability's notes are a list."""
import re

from src.server.loader.patch_notes import HEADING, REF, per_level, render_wikitext
from src.server.models.raw_source import RawSource, WikiText

# A data template's parameter starts a line: "|description  = …" (Template:Data Veigar/…, Template:Rune data …).
PARAM = re.compile(r"^\|[ \t]*([\w -]+?)[ \t]*=[ \t]*", re.M)
TEMPLATE_END = re.compile(r"^\}\}[ \t]*$", re.M)
SHOWN_PARAM = re.compile(r"^(description|leveling|notes)(\d*)$")
COMMENT = re.compile(r"<!--.*?-->", re.S)
LINE_BREAK = re.compile(r"<br\s*/?>|</?(?:ul|ol|p|div)\b[^>]*>", re.I)
LIST_ENTRY = re.compile(r"<li[^>]*>", re.I)
HTML_TAG = re.compile(r"</?[a-z]\w*[^>]*>", re.I)
LIST_MARKER = re.compile(r"^([*#]*)[:\s]*")
EFFECT_KINDS = {"pass": "Passive", "act": "Active"}  # Module:ItemData's effects: pass, pass2, act, …
# The ability box's classification is free text per data template ("spellaoe" next to "Area of effect"), and the wiki
# is reworking it, so values are shown as written except booleans and the one known code.
SPELL_EFFECTS = {"spellaoe": "Area damage"}
COUNTERS = {"spellshield": "Blocked by spell shields", "projectile": "Projectile", "grounded": "Disabled by grounding",
            "knockdown": "Interrupted by knockdown", "callforhelp": "Draws minion aggro"}
BOOLEANS = {"true": "yes", "false": "no"}


def with_hover_text(positional: list[str], named: dict) -> str:
    # {{tt|950|Maximum range at center}}: the hover text explains the number, so it stays, in parentheses.
    return " ".join([positional[0], f"({positional[1]})"] if len(positional) > 1 and positional[1] else positional[:1])


def with_formula(positional: list[str], named: dict) -> str:
    # {{pp|0 to 100 for 11|0 to 60|formula=1% per 0.6% of missing health}}: the range alone hides the growth.
    basis = ": ".join(filter(None, [named.get("type", "level"), named.get("formula")]))
    return per_level(positional, named | {"type": basis})


# patch_notes' renderers keep a patch note line short; the descriptions keep the explanations.
TEXT_RENDERERS = {"tt": with_hover_text, "pp": with_formula}
# A cast time lists its cases: "0.25 (Initial cast) / None (Recast)".
CAST_TIME_RENDERERS = {"dv": lambda positional, named: " / ".join(positional)}


def with_texts(sources: dict[str, RawSource]) -> dict[str, RawSource]:
    return {key: source.copy(update={"texts": wiki_texts(source)}) for key, source in sources.items()}


def wiki_texts(source: RawSource) -> list[WikiText]:
    texts = data_texts(source.wiki_data)  # a summoner spell's effect is its description, so it comes first
    data_templates = [template for template in source.wiki if template.title.startswith("Template:")]
    for template in source.wiki:
        if template not in data_templates:
            texts += notes_texts(template.text)
        elif template == data_templates[0]:
            texts += template_texts(template.text)
        else:  # a recast's or upgrade's template (champion_builder.spell_sources), labeled with its name
            name = template.title.split("/", 1)[-1]  # like champion_builder._wiki_by_name: Elise's "Spider Form / Human Form"
            texts += [text.copy(update={"label": f"{name}: {text.label}"}) for text in template_texts(template.text)]
    return texts


def template_texts(wikitext: str) -> list[WikiText]:
    texts = []
    params = template_params(wikitext)
    for name, value in params:
        shown = SHOWN_PARAM.match(name)
        text = wikitext_to_lines(value) if shown else ""
        if text:
            texts.append(WikiText(label=" ".join(filter(None, [shown.group(1).capitalize(), shown.group(2)])), text=text))
    classification = classification_text(dict(params))
    return texts + [WikiText(label="Classification", text=classification)] if classification else texts


def classification_text(params: dict[str, str]) -> str:
    def value(name: str, renderers: dict | None = None) -> str:
        text = " ".join(wikitext_to_lines(params.get(name, ""), renderers).splitlines())
        return BOOLEANS.get(text.lower(), text)

    effect = value("spelleffects")
    damage = ", ".join(filter(None, [SPELL_EFFECTS.get(effect, effect), value("damagetype")]))
    lines = [joined({"Targeting": value("targeting"), "Affects": value("affects")}), joined({"Damage": damage}),
             joined({label: value(name) for name, label in COUNTERS.items()}),
             joined({"Cast time": value("cast time", CAST_TIME_RENDERERS), "Cooldown starts": value("cdstart")})]
    return "\n".join(filter(None, lines))


def blocked_by_spell_shields(template: str) -> bool:
    """The loader's default for an ability: only a plain "True". "Special" (partly blocked, e.g. one instance of
    several) and a missing value are decided by hand; the classification text shows them."""
    return dict(template_params(template)).get("spellshield", "").strip().lower() == "true"


def joined(fields: dict[str, str]) -> str:
    return " · ".join(f"{label}: {text}" for label, text in fields.items() if text)


def template_params(wikitext: str) -> list[tuple[str, str]]:
    # The template's own "}}" is the last one alone on a line; nested templates may close on their own lines too.
    ends = list(TEMPLATE_END.finditer(wikitext))
    body = wikitext[:ends[-1].start()] if ends else wikitext
    starts = list(PARAM.finditer(body))
    bounds = [match.start() for match in starts[1:]] + [len(body)]
    return [(match.group(1).strip(), body[match.end():end].strip()) for match, end in zip(starts, bounds)]


def notes_texts(article: str) -> list[WikiText]:
    text = wikitext_to_lines(section(article, "Notes"))
    return [WikiText(label="Notes", text=text)] if text else []


def section(article: str, title: str) -> str:
    headings = list(HEADING.finditer(article))
    for index, heading in enumerate(headings):
        if heading.group(2) == title:
            level = len(heading.group(1))
            end = next((later.start() for later in headings[index + 1:] if len(later.group(1)) <= level), len(article))
            return article[heading.end():end]
    return ""


def data_texts(wiki_data: dict) -> list[WikiText]:
    texts = []
    if isinstance(wiki_data.get("effect"), str):  # Module:SpellData (summoner spells)
        texts.append(WikiText(label="Effect", text=wikitext_to_lines(wiki_data["effect"])))
    for key, effect in (wiki_data.get("effects") or {}).items():
        if isinstance(effect, dict) and effect.get("description"):
            kind = EFFECT_KINDS.get(key.rstrip("0123456789"), key)
            label = f"{kind}: {effect['name']}" if effect.get("name") else kind
            texts.append(WikiText(label=label, text=wikitext_to_lines(effect["description"])))
    return [text for text in texts if text.text]


def wikitext_to_lines(wikitext: str, renderers: dict | None = None) -> str:
    text = LIST_ENTRY.sub("\n* ", LINE_BREAK.sub("\n", REF.sub("", COMMENT.sub("", wikitext))))
    lines = []
    for line in render_wikitext(HTML_TAG.sub("", text), TEXT_RENDERERS | (renderers or {})).splitlines():
        heading = HEADING.fullmatch(line.strip())  # a subsection inside the notes ("=== Bugs ===")
        line = heading.group(2) if heading else line
        marker = LIST_MARKER.match(line)
        content = re.sub(r"\s+", " ", line[marker.end():]).strip()
        depth = len(marker.group(1))
        if content:
            lines.append(f"{'  ' * (depth - 1)}• {content}" if depth else content)
    return "\n".join(lines)
