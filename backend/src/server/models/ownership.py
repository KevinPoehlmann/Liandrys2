from typing import TypeVar

from pydantic import BaseModel


Model = TypeVar("Model", bound=BaseModel)


def with_hand_made(stored: Model, sent: Model) -> Model:
    """The stored document with only the hand-made fields of the request. What the loader owns stays as stored, so an
    editor opened before a hotfix can't undo it, and an AI draft can't write numbers."""
    updates = {name: getattr(sent, name) for name in stored.HAND_MADE}
    updates |= {name: with_hand_made(getattr(stored, name), getattr(sent, name)) for name in stored.NESTED}
    updates |= {name: _merged_by_key(getattr(stored, name), getattr(sent, name), key)
                for name, key in getattr(stored, "NESTED_BY_KEY", {}).items()}
    return stored.copy(update=updates)


def _merged_by_key(stored: list[Model], sent: list[Model], key: str) -> list[Model]:
    """The request's list: known entries merged like a nested model, new ones without the loader's data."""
    stored_by_key = {getattr(entry, key): entry for entry in stored}
    return [with_hand_made(stored_by_key[getattr(entry, key)], entry) if getattr(entry, key) in stored_by_key
            else _without_loader_data(entry) for entry in sent]


def _without_loader_data(entry: Model) -> Model:
    # Required loader fields (name, image) can only come from the request; the rest starts empty, as if just loaded.
    fields = entry.__fields__
    return entry.copy(update={name: fields[name].get_default() for name in entry.LOADER_OWNED
                              if not fields[name].required})
