from typing import Generic, TypeVar

from pydantic import BaseModel
from pydantic.generics import GenericModel

from src.server.models.change import Change


Document = TypeVar("Document")


class Saved(GenericModel, Generic[Document]):
    """The admin PUT's answer: the document as stored, plus what the data checks found but didn't reject."""
    document: Document
    warnings: list[str] = []
    copied: list[str] = []  # where the save was copied forward to, one line per later patch: "16.22.1: Q, W"


class PatchChanges(BaseModel):
    patch: str
    changes: list[Change]


class SlotHistory(BaseModel):
    """A slot whose previous patch is unvalidated: the changes of every patch since its last validated version."""
    slot: str  # "q", an extra ability's key, or "document" for the types validated as a whole
    name: str
    patches: list[PatchChanges]  # oldest first, ending with the edited patch
