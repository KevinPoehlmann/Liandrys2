import asyncio
from unittest.mock import AsyncMock, Mock

from bson import ObjectId

from src.server.models.change import patch_note
from src.server.models.champion import Champion
from src.server.models.item import Item
from src.server.models.passive import ItemPassive
from src.server.models.saved import PatchChanges
from src.server.routes import patch_history
from src.server.routes.patch_history import _sent, copy_forward, histories
from src.tests.test_routes import load


def version(document, patch: str):
    return document.copy(update={"patch": patch, "id": str(ObjectId())}, deep=True)


def riven(patch: str, validated: bool = True, changes: tuple[str, ...] = ()) -> Champion:
    champion = version(Champion.parse_obj(load("test_group/champions/riven.json")), patch)
    champion.q.validated = validated
    champion.q.changes = [patch_note(text) for text in changes]
    champion.refresh_validated()
    return champion


def with_q_edited(champion: Champion, validated: bool = True) -> Champion:
    saved = champion.copy(deep=True)
    saved.q.assumptions = ["edited"]
    saved.q.validated = validated
    saved.refresh_validated()
    return saved


def copied_forward(stored, saved, later: list) -> tuple[list, list[str], list[str]]:
    update = AsyncMock()
    copied, warnings = asyncio.run(copy_forward(stored, saved, [stored, *later], update, None))
    return [call.args[0] for call in update.await_args_list], copied, warnings


class TestHistory:

    def test_the_changes_of_every_patch_since_the_last_validated_one(self):
        versions = [riven("16.21.1"), riven("16.22.1", False, ("Q damage up",)),
                    riven("16.23.1", False, ("Q cooldown down",))]

        [found] = histories(versions[-1], versions)

        assert (found.slot, found.name) == ("q", versions[-1].q.name)
        assert found.patches == [PatchChanges(patch="16.22.1", changes=[patch_note("Q damage up")]),
                                 PatchChanges(patch="16.23.1", changes=[patch_note("Q cooldown down")])]

    def test_none_when_the_previous_patch_is_validated(self):
        versions = [riven("16.22.1"), riven("16.23.1", False, ("Q damage up",))]

        assert histories(versions[-1], versions) == []

    def test_none_for_a_slot_that_was_never_validated(self):
        versions = [riven("16.22.1", False), riven("16.23.1", False)]

        assert histories(versions[-1], versions) == []

    def test_none_for_a_validated_slot(self):
        versions = [riven("16.21.1"), riven("16.22.1", False), riven("16.23.1")]

        assert histories(versions[-1], versions) == []


class TestCopyForward:

    def test_a_save_reaches_every_later_untouched_patch_unvalidated(self):
        stored = riven("16.22.1", False)

        updated, copied, warnings = copied_forward(stored, with_q_edited(stored),
                                                   [riven("16.23.1", False), riven("16.24.1", False)])

        assert [champion.patch for champion in updated] == ["16.23.1", "16.24.1"]
        assert all(champion.q.assumptions == ["edited"] and not champion.q.validated for champion in updated)
        assert copied == [f"16.23.1: {stored.q.name}", f"16.24.1: {stored.q.name}"]
        assert warnings == []

    def test_a_patch_edited_by_hand_stops_it(self):
        stored = riven("16.22.1", False)
        by_hand = riven("16.23.1", False)
        by_hand.q.assumptions = ["by hand"]

        updated, copied, warnings = copied_forward(stored, with_q_edited(stored), [by_hand, riven("16.24.1", False)])

        assert updated == [] and copied == []
        assert warnings == [f"{stored.q.name}: not copied to 16.23.1 and later, it differs there "
                            "(edited by hand, or renamed by the loader)"]

    def test_a_validated_save_reaches_validated_patches_and_keeps_them_validated(self):
        # A fix to a validated ability: the loader found nothing in between that breaks the rules.
        stored = riven("16.22.1")

        updated, _, warnings = copied_forward(stored, with_q_edited(stored), [riven("16.23.1"), riven("16.24.1", False)])

        assert [(champion.patch, champion.q.validated) for champion in updated] == [("16.23.1", True),
                                                                                   ("16.24.1", False)]
        assert updated[0].validated and not updated[1].validated
        assert warnings == []

    def test_an_unvalidated_save_stops_at_a_validated_patch(self):
        stored = riven("16.22.1")

        updated, _, warnings = copied_forward(stored, with_q_edited(stored, validated=False), [riven("16.23.1")])

        assert updated == []
        assert warnings == [f"{stored.q.name}: not copied to 16.23.1 and later, it is validated there and this save "
                            "isn't"]

    def test_only_the_changed_slots_are_copied(self):
        stored = riven("16.22.1", False)
        later = riven("16.23.1", False)
        later.w.assumptions = ["w by hand"]

        [updated], _, warnings = copied_forward(stored, with_q_edited(stored), [later])

        assert updated.q.assumptions == ["edited"]
        assert updated.w.assumptions == ["w by hand"]
        assert warnings == []

    def test_validating_alone_copies_nothing(self):
        stored = riven("16.22.1", False)
        saved = stored.copy(deep=True)
        saved.q.validated = True

        assert copied_forward(stored, saved, [riven("16.23.1", False)]) == ([], [], [])

    def test_not_where_the_copy_breaks_the_simulation(self):
        # The save uses a named value the later patch doesn't have anymore.
        stored = riven("16.22.1", False)
        stored.q.values["OnlyBefore"] = "5"
        saved = with_q_edited(stored)
        saved.q.cooldown = "OnlyBefore"

        updated, copied, [warning] = copied_forward(stored, saved, [riven("16.23.1", False)])

        assert updated == [] and copied == []
        assert warning.startswith("Not copied to 16.23.1 and later, the simulation fails there")

    def test_an_items_inner_validation_flags_are_no_edit(self):
        # The loader unvalidates every effect of an item, the stored one still has its passive validated.
        stored = version(Item.parse_obj(load("test_group/items/sheen.json")), "16.22.1")
        later = version(stored, "16.23.1")
        for container in later.containers:
            container.validated = False
        later.refresh_validated()
        saved = stored.copy(deep=True)
        saved.passives[0].assumptions = ["edited"]

        [updated], copied, _ = copied_forward(stored, saved, [later])

        assert updated.passives[0].assumptions == ["edited"]
        assert not updated.validated
        assert copied == ["16.23.1: Sheen"]

    def test_an_items_containers_keep_their_own_validation(self):
        stored = version(Item.parse_obj(load("test_group/items/sheen.json")), "16.22.1")
        stored.passives = [ItemPassive(name="Spellblade", validated=True), ItemPassive(name="Second")]
        later = version(stored, "16.23.1")
        saved = stored.copy(deep=True)
        saved.passives[1].assumptions = ["edited"]

        [updated], _, _ = copied_forward(stored, saved, [later])

        assert [passive.validated for passive in updated.passives] == [True, False]

    def test_a_failure_in_a_later_patch_is_only_a_warning(self, monkeypatch):
        monkeypatch.setattr(patch_history, "alert_logger", Mock())
        stored = riven("16.22.1", False)
        update = AsyncMock(side_effect=OSError("connection lost"))

        copied, warnings = asyncio.run(copy_forward(stored, with_q_edited(stored), [stored, riven("16.23.1", False)],
                                                    update, None))

        assert copied == []
        assert warnings == ["Not copied to 16.23.1 and later: OSError: connection lost"]
        patch_history.alert_logger.error.assert_called_once()


def test_extra_abilities_are_added_and_removed_by_key():
    nidalee = Champion.parse_obj(load("test_group/champions/nidalee.json"))
    takedown, pounce, swipe = nidalee.extra_abilities
    saved = nidalee.copy(update={"extra_abilities": [pounce, swipe]})
    later = nidalee.copy(update={"extra_abilities": [takedown, pounce]})

    sent = _sent(later, saved, {"takedown", "swipe"})

    assert [extra.key for extra in sent.extra_abilities] == ["pounce", "swipe"]
    assert sent.q == later.q
