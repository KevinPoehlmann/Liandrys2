import pytest

from src.server.models.champion import Champion
from src.server.models.enums import Actor
from src.server.models.request import Rank
from src.server.simulation.ability_points import check_ability_points, learnable
from src.server.simulation.exceptions import ComboError, DataError


def ranks(q: int, w: int, e: int, r: int) -> Rank:
    return Rank(q=q, w=w, e=e, r=r)


def check(champion: Champion, level: int, rank: Rank) -> None:
    check_ability_points(champion, level, rank, Actor.BLUE)


@pytest.fixture
def vayne(load_champion) -> Champion:
    return load_champion("vayne")


@pytest.fixture
def udyr(vayne) -> Champion:
    for slot in "qwer":
        getattr(vayne, slot).maxrank = 6
        getattr(vayne, slot).rank_levels = [1, 3, 5, 7, 9, 11]
    return vayne


@pytest.fixture
def yuumi(vayne) -> Champion:
    vayne.w.rank_levels = [2, 3, 5, 7, 9]
    vayne.w.free_rank_levels = [1]
    return vayne


@pytest.fixture
def aphelios(vayne) -> Champion:
    for slot in "qwe":
        getattr(vayne, slot).maxrank = 6
        getattr(vayne, slot).rank_levels = [1, 1, 3, 5, 7, 9]
    vayne.r.free_rank_levels = [6, 11, 16]
    return vayne


class TestLearnable():

    def test_one_point_per_level(self):
        assert learnable([1, 1, 1], 3)
        assert not learnable([1, 1, 1, 1], 3)

    def test_the_latest_rank_last(self):
        # Q 5 and W 5 both need level 9: one of them can only come at level 10.
        assert learnable([1, 3, 5, 7, 9] * 2, 10)
        assert not learnable([1, 3, 5, 7, 9, 1, 3, 5, 7, 9], 9)


class TestCheckAbilityPoints():

    @pytest.mark.parametrize("level, rank", [(1, ranks(1, 0, 0, 0)), (6, ranks(3, 1, 1, 1)), (18, ranks(5, 5, 5, 3)),
                                             (20, ranks(5, 5, 5, 3)), (5, ranks(0, 0, 0, 0))])
    def test_learnable_ranks_pass(self, vayne, level, rank):
        check(vayne, level, rank)

    @pytest.mark.parametrize("level, rank, message", [
        (5, ranks(1, 1, 1, 1), "R rank 1 needs level 6, not 5"),
        (4, ranks(3, 0, 0, 0), "Q rank 3 needs level 5, not 4"),
        (6, ranks(3, 2, 2, 0), "7 ability points spent, but level 6 has only 6"),
        (20, ranks(6, 5, 5, 3), "Q has 5 ranks, not 6"),
    ])
    def test_unlearnable_ranks_fail(self, vayne, level, rank, message):
        with pytest.raises(ComboError, match=message):
            check(vayne, level, rank)

    def test_udyr_spends_a_point_on_every_level_up_to_20(self, udyr):
        check(udyr, 20, ranks(6, 6, 6, 2))
        with pytest.raises(ComboError, match="19 ability points spent, but level 18"):
            check(udyr, 18, ranks(6, 6, 6, 1))

    def test_yuumis_free_w_costs_no_point(self, yuumi):
        check(yuumi, 1, ranks(1, 1, 0, 0))
        check(yuumi, 3, ranks(1, 2, 1, 0))

    def test_a_free_rank_is_always_there(self, yuumi):
        with pytest.raises(ComboError, match="W is rank 1 for free at level 1, not 0"):
            check(yuumi, 1, ranks(1, 0, 0, 0))

    def test_nidalee_starts_with_a_free_r(self, load_champion):
        nidalee = load_champion("nidalee")
        check(nidalee, 1, ranks(1, 0, 0, 1))
        check(nidalee, 6, ranks(3, 1, 1, 2))
        with pytest.raises(ComboError, match="R is rank 1 for free at level 1, not 0"):
            check(nidalee, 1, ranks(1, 0, 0, 0))

    def test_aphelios_buys_stats_while_his_r_ranks_up_by_itself(self, aphelios):
        check(aphelios, 2, ranks(2, 0, 0, 0))
        check(aphelios, 18, ranks(6, 6, 6, 3))
        with pytest.raises(ComboError, match="R rank 3 needs level 16, not 11"):
            check(aphelios, 11, ranks(4, 4, 3, 3))

    def test_missing_rank_levels_are_a_data_error(self, vayne):
        vayne.q.rank_levels = []

        with pytest.raises(DataError, match="Q has no level requirement for rank 1"):
            check(vayne, 1, ranks(1, 0, 0, 0))
