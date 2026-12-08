"""Validating across patches: an edited slot's changes since its last validated patch, and copying a save forward into
the later patches that still hold an untouched, unvalidated copy of it."""
from dataclasses import dataclass
from typing import Awaitable, Callable

from fastapi import HTTPException
from pydantic import BaseModel

from src.server.database import fetch_live_patch_names
from src.server.models.change import Change
from src.server.models.champion import NewChampion
from src.server.models.ownership import Model, hand_made_part, with_hand_made
from src.server.models.saved import PatchChanges, SlotHistory
from src.server.simulation.data_checks import check
from src.server.utils.logger import alert_logger


WHOLE = "document"
CHAMPION_SLOTS = ("passive", "q", "w", "e", "r")


@dataclass
class Slot:
    """What has its own `changes` and validation: a champion's passive or ability, or a whole item, rune or spell
    (the loader writes their changes on the document and unvalidates all their containers together)."""
    name: str
    owner: BaseModel  # holds the changes and the hand-made part
    containers: list  # hold the validated flags

    @property
    def validated(self) -> bool:
        return all(container.validated for container in self.containers)

    @property
    def changes(self) -> list[Change]:
        return self.owner.changes


def slots(document: Model) -> dict[str, Slot]:
    """By keys that stay the same across patches: extra abilities by their key, not their position."""
    if isinstance(document, NewChampion):
        containers = {slot: getattr(document, slot) for slot in CHAMPION_SLOTS}
        containers |= {extra.key: extra for extra in document.extra_abilities}
        return {key: Slot(container.name, container, [container]) for key, container in containers.items()}
    return {WHOLE: Slot(document.name, document, document.containers)}


async def live_versions(versions: list[Model]) -> list[Model]:
    """The document's versions in patch order, oldest first; the PBE preview is left out."""
    by_patch = {version.patch: version for version in versions}
    return [by_patch[patch] for patch in await fetch_live_patch_names() if patch in by_patch]


async def history_of(document: Model, versions: Callable[[Model], Awaitable[list[Model]]]) -> list[SlotHistory]:
    return histories(document, await live_versions(await versions(document)))


def histories(document: Model, versions: list[Model]) -> list[SlotHistory]:
    """The unvalidated slots whose previous patch is unvalidated too, back to their last validated version. A slot
    that was never validated has no history: it is entered from the current data."""
    earlier, _ = _split(versions, document.patch)
    found = []
    for key, slot in slots(document).items():
        if slot.validated:
            continue
        patches = [PatchChanges(patch=document.patch, changes=slot.changes)]
        for version in reversed(earlier):
            before = slots(version).get(key)
            if before is None:
                break
            if before.validated:
                if len(patches) > 1:
                    found.append(SlotHistory(slot=key, name=slot.name, patches=patches[::-1]))
                break
            patches.append(PatchChanges(patch=version.patch, changes=before.changes))
    return found


async def copy_forward(stored: Model, saved: Model, versions: list[Model], update: Callable[[Model], Awaitable],
                       load_part: Callable[[Model], Awaitable[None]] | None) -> tuple[list[str], list[str]]:
    """Copies the slots this save changed into the later patches, as long as a patch still holds an untouched copy of
    the stored state (equal hand-made part). A copy keeps that patch's validation: an unvalidated one has its own
    changes to build in, a validated one had none that break the rules (the loader's judgement), so a validated save
    may go there too, an unvalidated one may not. Stops per slot at the first patch that differs, everything after it
    comes from that patch. Answers the copied lines and the warnings."""
    _, later = _split(versions, stored.patch)
    before, after = _parts(stored), _parts(saved)
    saved_slots = slots(saved)
    names = {key: slot.name for key, slot in (slots(stored) | slots(saved)).items()}
    open_keys = {key for key in before.keys() | after.keys() if before.get(key) != after.get(key)}
    copied, warnings = [], []
    for version in later:
        stopped = _stopped(version, open_keys, before, saved_slots)
        warnings += [f"{names[key]}: not copied to {version.patch} and later, {reason}"
                     for key, reason in stopped.items()]
        open_keys -= stopped.keys()
        if not open_keys:
            break
        if problem := await _copied_into(version, saved, open_keys, update, load_part):
            warnings.append(f"Not copied to {version.patch} and later{problem}")
            break
        copied.append(f"{version.patch}: {', '.join(names[key] for key in sorted(open_keys))}")
    return copied, warnings


async def _copied_into(version: Model, saved: Model, keys: set[str], update: Callable[[Model], Awaitable],
                       load_part: Callable[[Model], Awaitable[None]] | None) -> str | None:
    """Writes the saved slots `keys` into `version`, or answers why not. The save itself is already stored, so any
    failure here may only become a warning: a 500 would hide that save and leave the editor with an old ETag."""
    try:
        merged = await _with_slots(version, saved, keys, load_part)
        found = check(version, merged)
        if found.errors:
            return ", the simulation fails there: " + " | ".join(found.errors)
        merged.refresh_validated()
        await update(merged)
    except HTTPException as error:
        return f": {error.detail}"
    except Exception as error:
        alert_logger.error(f"Copying {version.name} forward to {version.patch} failed: {error}", exc_info=error)
        return f": {type(error).__name__}: {error}"
    return None


def _split(versions: list[Model], patch: str) -> tuple[list[Model], list[Model]]:
    patches = [version.patch for version in versions]
    if patch not in patches:  # the PBE preview comes after every live patch
        return versions, []
    index = patches.index(patch)
    return versions[:index], versions[index + 1:]


def _parts(document: Model) -> dict[str, dict]:
    return {key: hand_made_part(slot.owner) for key, slot in slots(document).items()}


def _stopped(version: Model, keys: set[str], before: dict[str, dict], saved: dict[str, Slot]) -> dict[str, str]:
    # A loader rename (rename_hand_made) also makes the parts differ: copying would undo it, so it stops too.
    version_slots, version_parts = slots(version), _parts(version)
    stopped = {}
    for key in keys:
        if version_parts.get(key) != before.get(key):
            stopped[key] = "it differs there (edited by hand, or renamed by the loader)"
        elif key in version_slots and version_slots[key].validated and not (key in saved and saved[key].validated):
            stopped[key] = "it is validated there and this save isn't"
    return stopped


async def _with_slots(version: Model, saved: Model, keys: set[str],
                      load_part: Callable[[Model], Awaitable[None]] | None) -> Model:
    """`version` with the saved slots `keys`, merged like a PUT, each keeping the version's validation: per container
    where the version has it (an item's active and passives are validated one by one), else the slot's."""
    sent = _sent(version, saved, keys).copy(deep=True)  # deep: the merge shares the sent objects, flags change below
    merged = with_hand_made(version, sent)
    version_slots = slots(version)
    for key, slot in slots(merged).items():
        if key in keys:
            before = version_slots.get(key)
            flags = {_identity(container): container.validated for container in before.containers} if before else {}
            for container in slot.containers:
                container.validated = flags.get(_identity(container), bool(before and before.validated))
    if load_part:
        await load_part(merged)
    return merged


def _identity(container: BaseModel) -> tuple[type, str]:
    return type(container), container.name


def _sent(version: Model, saved: Model, keys: set[str]) -> Model:
    """A request body holding the saved slots `keys` and the version's own everywhere else."""
    if not isinstance(version, NewChampion):
        return saved
    saved_extras = {extra.key: extra for extra in saved.extra_abilities}
    version_keys = {extra.key for extra in version.extra_abilities}
    extras = [saved_extras.get(extra.key) if extra.key in keys else extra for extra in version.extra_abilities]
    extras = [extra for extra in extras if extra is not None]  # removed by the save
    extras += [extra for key, extra in saved_extras.items() if key in keys and key not in version_keys]
    return version.copy(update={key: getattr(saved, key) for key in CHAMPION_SLOTS if key in keys}
                        | {"extra_abilities": extras})
