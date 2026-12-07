from pydantic import BaseModel

from src.server.models.champion import WikiTemplate


class WikiText(BaseModel):
    label: str  # "Description", "Leveling 2", "Notes", "Passive: Spellblade"
    text: str  # readable, one line per paragraph or bullet point ("• ", nested ones indented)


class RawSource(BaseModel):
    """What the loader downloaded for one container, unchanged: the editor shows it next to the form, and AI drafts
    read it. Admin API only, like the raw documents it comes from."""
    wiki: list[WikiTemplate] = []  # wikitext: the ability's data template, the article (notes)
    wiki_data: dict = {}  # the entry in a wiki data module (Module:ItemData, Module:SpellData)
    record: dict = {}  # CommunityDragon's record the values and the tooltip come from
    texts: list[WikiText] = []  # the wiki's descriptions and notes as readable text, made from `wiki` and `wiki_data`


class SpellChoice(BaseModel):
    """A CDragon spell of the champion that a new extra ability can take its data from."""
    spell: str  # ExtraAbility.spell
    name: str  # "" for a spell without a display name (Aphelios' weapon Qs)
    icon: str | None  # a key of Champion.icons, the suggestion for ExtraAbility.icon
