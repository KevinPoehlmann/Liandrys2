from typing import TypeVar

from pydantic import BaseModel


Model = TypeVar("Model", bound=BaseModel)


def with_hand_made(stored: Model, sent: Model) -> Model:
    """The stored document with only the hand-made fields of the request. What the loader owns stays as stored, so an
    editor opened before a hotfix can't undo it, and an AI draft can't write numbers."""
    updates = {name: getattr(sent, name) for name in stored.HAND_MADE}
    updates |= {name: with_hand_made(getattr(stored, name), getattr(sent, name)) for name in stored.NESTED}
    return stored.copy(update=updates)
