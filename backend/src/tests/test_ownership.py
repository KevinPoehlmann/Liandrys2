import pytest

from src.server.models.ability import Ability, ChampionAbility, ExtraAbility
from src.server.models.champion import NewChampion
from src.server.models.item import NewItem
from src.server.models.passive import ChampionPassive, Passive
from src.server.models.rune import NewRune
from src.server.models.summonerspell import NewSummonerspell


@pytest.mark.parametrize("model", [Ability, NewSummonerspell, Passive, NewRune, NewItem, ChampionAbility, ExtraAbility,
                                   ChampionPassive, NewChampion])
def test_every_field_has_exactly_one_owner(model):
    """A new field nobody assigned would be dropped by the admin PUT (or, unlisted as loader-owned, overwrite a hotfix)."""
    owners = [model.HAND_MADE, model.NESTED, set(getattr(model, "NESTED_BY_KEY", {})), model.LOADER_OWNED]

    assert sum(len(owner) for owner in owners) == len(set().union(*owners))
    assert set().union(*owners) == set(model.__fields__)
