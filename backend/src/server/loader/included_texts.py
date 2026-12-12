"""The texts a tooltip includes with `{{ key }}`: other spells' names, the shared item texts (Item_Cooldown), and
variants picked by a value at runtime (`{{ Spell_KhazixQ_Tooltip_@IsEvolved@ }}`)."""
import re
from collections.abc import Iterable, Mapping

# Only the part before a placeholder: a variant's key is completed by a value the game knows at runtime.
INCLUDED_TEXT = re.compile(r"\{\{\s*(\w+)")


def included_keys(texts: Iterable[str], strings: Mapping[str, str]) -> set[str]:
    """Every key the texts include, nested ones too. `strings` has lower-case keys like lol.stringtable.json; an
    include that names no key exactly takes all its variants (spell_khazixq_tooltip_0, _1)."""
    found: set[str] = set()
    pending = list(texts)
    while pending:
        for name in INCLUDED_TEXT.findall(pending.pop()):
            prefix = name.lower()
            keys = {prefix} if prefix in strings else {key for key in strings if key.startswith(prefix)}
            for key in keys - found:
                found.add(key)
                pending.append(strings[key])
    return found


def with_included(selected: Mapping[str, str], strings: Mapping[str, str]) -> dict[str, str]:
    """The selected entries plus what they include, for the raw documents."""
    return dict(selected) | {key: strings[key] for key in included_keys(selected.values(), strings)}


def tooltip_strings(tooltip: str, strings: Mapping[str, str]) -> dict[str, str]:
    """`strings` with lower-case keys, like the builders read the raw documents' strings."""
    return {key: strings[key] for key in sorted(included_keys([tooltip], strings))}
