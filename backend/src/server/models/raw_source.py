from pydantic import BaseModel

from src.server.models.champion import WikiTemplate


class RawSource(BaseModel):
    """What the loader downloaded for one container, unchanged: the editor shows it next to the form, and AI drafts
    read it. Admin API only, like the raw documents it comes from."""
    wiki: list[WikiTemplate] = []  # wikitext: the ability's data template, the article (notes)
    wiki_data: dict = {}  # the entry in a wiki data module (Module:ItemData, Module:SpellData)
    record: dict = {}  # CommunityDragon's record the values and the tooltip come from
