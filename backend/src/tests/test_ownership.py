import pytest

from src.server.models.ability import Ability
from src.server.models.item import NewItem
from src.server.models.passive import Passive
from src.server.models.rune import NewRune
from src.server.models.summonerspell import NewSummonerspell


@pytest.mark.parametrize("model", [Ability, NewSummonerspell, Passive, NewRune, NewItem])
def test_every_field_has_exactly_one_owner(model):
    """A new field nobody assigned would be dropped by the admin PUT (or, unlisted as loader-owned, overwrite a hotfix)."""
    owners = [model.HAND_MADE, model.NESTED, model.LOADER_OWNED]

    assert sum(len(owner) for owner in owners) == len(set().union(*owners))
    assert set().union(*owners) == set(model.__fields__)
