from typing import Generic, TypeVar

from pydantic.generics import GenericModel


Document = TypeVar("Document")


class Saved(GenericModel, Generic[Document]):
    """The admin PUT's answer: the document as stored, plus what the data checks found but didn't reject."""
    document: Document
    warnings: list[str] = []
