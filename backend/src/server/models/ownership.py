import json
from copy import deepcopy
from enum import Enum
from hashlib import sha256
from typing import TypeVar

from pydantic import BaseModel
from pydantic.json import pydantic_encoder
from pydantic.schema import get_flat_models_from_model, get_model_name_map


Model = TypeVar("Model", bound=BaseModel)


def with_hand_made(stored: Model, sent: Model) -> Model:
    """The stored document with only the hand-made fields of the request. What the loader owns stays as stored, so an
    editor opened before a hotfix can't undo it, and an AI draft can't write numbers."""
    updates = {name: _taken_whole(getattr(sent, name)) for name in stored.HAND_MADE}
    updates |= {name: with_hand_made(getattr(stored, name), getattr(sent, name)) for name in stored.NESTED}
    updates |= {name: _merged_by_key(getattr(stored, name), getattr(sent, name), key)
                for name, key in getattr(stored, "NESTED_BY_KEY", {}).items()}
    return stored.copy(update=updates)


def hand_made_part(model: BaseModel) -> dict:
    """What `with_hand_made` takes from a request, as plain data and without any `validated` flag: equal parts in two
    patches mean the later one is still an untouched copy."""
    return _without_validated(_hand_made(model))


def hand_made_tag(model: BaseModel) -> str:
    """The document's ETag: a hash of its hand-made part, validation included. The PUT compares it with the one the
    editor loaded, so a save from a stale tab can't revert a newer save. Loader-only changes (a hotfix's numbers) keep
    it, since the PUT keeps the stored loader part anyway."""
    part = json.dumps(_hand_made(model), sort_keys=True, default=pydantic_encoder)
    return f'"{sha256(part.encode()).hexdigest()[:16]}"'


def _hand_made(model: BaseModel) -> dict:
    part = model.dict(include=set(model.HAND_MADE))
    part |= {name: _hand_made(getattr(model, name)) for name in model.NESTED}
    part |= {name: {getattr(entry, key): _hand_made(entry) for entry in getattr(model, name)}
             for name, key in getattr(model, "NESTED_BY_KEY", {}).items()}
    return part


def _without_validated(value):
    # Item.active and .passives are taken whole, so their flags sit deeper than the HAND_MADE sets show.
    if isinstance(value, dict):
        return {key: _without_validated(entry) for key, entry in value.items() if key != "validated"}
    if isinstance(value, list):
        return [_without_validated(entry) for entry in value]
    return value


def _merged_by_key(stored: list[Model], sent: list[Model], key: str) -> list[Model]:
    """The request's list: known entries merged like a nested model, new ones without the loader's data."""
    stored_by_key = {getattr(entry, key): entry for entry in stored}
    return [with_hand_made(stored_by_key[getattr(entry, key)], entry) if getattr(entry, key) in stored_by_key
            else _without_loader_data(entry) for entry in sent]


def editor_schema(document: type[BaseModel]) -> dict:
    """The document's JSON schema for the admin editor's generic form, plus what Pydantic 1 leaves out: `readOnly` on
    what the loader owns, `nullable` on optional fields, `propertyNames` on dicts with enum keys. The editor relies on
    these hints, not on Pydantic's output, so a Pydantic upgrade only changes this function."""
    schema = deepcopy(document.schema())  # Pydantic caches the schema dict, so it must not be changed in place
    models = get_flat_models_from_model(document)  # the document itself and everything it uses, enums too
    names = get_model_name_map(models)
    for model in models - {document}:
        if issubclass(model, BaseModel):
            _add_field_hints(schema["definitions"][names[model]], model)
    _add_field_hints(schema, document)
    _mark_loader_owned(schema, document, schema["definitions"], names)
    return schema


def _add_field_hints(model_schema: dict, model: type[BaseModel]) -> None:
    for field in model.__fields__.values():
        hints = model_schema["properties"][field.alias]
        if field.allow_none:
            hints["nullable"] = True
        key_type = getattr(field.key_field, "type_", None)
        if isinstance(key_type, type) and issubclass(key_type, Enum):
            hints["propertyNames"] = {"enum": [member.value for member in key_type]}


def _mark_loader_owned(model_schema: dict, model: type[BaseModel], definitions: dict, names: dict) -> None:
    # Follows the same sets as `with_hand_made`: in a container taken whole (Item.active) only the loader data that
    # the PUT drops is fixed, its required fields (the name) come from the editor.
    for name in model.LOADER_OWNED:
        model_schema["properties"][model.__fields__[name].alias]["readOnly"] = True
    for name in model.HAND_MADE:
        whole = model.__fields__[name].type_
        if _is_container(whole):
            properties = definitions[names[whole]]["properties"]
            for field in _loader_data(whole):
                properties[whole.__fields__[field].alias]["readOnly"] = True
    for name in model.NESTED:
        nested = model.__fields__[name].type_
        _mark_loader_owned(definitions[names[nested]], nested, definitions, names)
    # An entry's key is its identity (the merge and Buff.replaces use it): the editor sets it when adding the entry,
    # a form change would be a removal plus an addition.
    for name, key in getattr(model, "NESTED_BY_KEY", {}).items():
        nested = model.__fields__[name].type_
        _mark_loader_owned(definitions[names[nested]], nested, definitions, names)
        definitions[names[nested]]["properties"][nested.__fields__[key].alias]["readOnly"] = True


def _taken_whole(value):
    """A container the request brings whole (Item.active, .passives) starts without loader data. The loader keeps an
    item's numbers on the item, so numbers in there would override them."""
    if isinstance(value, list):
        return [_taken_whole(entry) for entry in value]
    return _without_loader_data(value) if _is_container(type(value)) else value


def _is_container(model) -> bool:
    return isinstance(model, type) and issubclass(model, BaseModel) and hasattr(model, "LOADER_OWNED")


def _loader_data(model: type[BaseModel]) -> list[str]:
    # Required loader fields (name, image) can only come from the request; the rest starts empty, as if just loaded.
    return [name for name in model.LOADER_OWNED if not model.__fields__[name].required]


def _without_loader_data(entry: Model) -> Model:
    return entry.copy(update={name: entry.__fields__[name].get_default() for name in _loader_data(type(entry))})
