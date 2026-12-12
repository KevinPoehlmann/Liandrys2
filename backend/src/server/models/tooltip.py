from pydantic import BaseModel

from src.server.models.enums import Actor
from src.server.models.request import SetupRequest


class TooltipSegment(BaseModel):
    text: str = ""
    style: str | None = None  # Riot's innermost tag around it: magicDamage, healing, keywordMajor, status, ...
    icon: str | None = None  # Riot's icon (%i:scaleAP%) instead of text
    unknown: bool = False  # a value only the game knows (@f1@), shown as "?"


class Tooltip(BaseModel):
    """A tooltip with its numbers for one build, as lines of segments; an empty line separates paragraphs."""
    lines: list[list[TooltipSegment]] = []


class TooltipRequest(SetupRequest):
    actor: Actor  # whose build the numbers are for
    patch: str  # whose items, runes and summoner spells to render


class TooltipResponse(BaseModel):
    abilities: dict[str, Tooltip] = {}  # passive, q, w, e, r and the extra abilities by key
    items: dict[str, Tooltip] = {}  # by `_id`, every item of the patch
    runes: dict[str, Tooltip] = {}  # by `_id`
    summonerspells: dict[str, Tooltip] = {}  # by `_id`
