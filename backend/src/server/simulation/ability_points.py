"""Which ranks a champion can have learned by its level: every level gives one ability point, every rank needs a
champion level (`rank_levels`), and ranks a script grants (`free_rank_levels`) cost no point. Udyr (4 × 6 ranks)
spends a point on every level, also on 19 and 20 in the top lane."""
from src.server.models.ability import ChampionAbility
from src.server.models.champion import Champion
from src.server.models.enums import ActionType, Actor
from src.server.models.request import Rank
from src.server.simulation.exceptions import ComboError, DataError


RANKED_SLOTS = (ActionType.Q, ActionType.W, ActionType.E, ActionType.R)


def check_ability_points(champion: Champion, level: int, ranks: Rank, actor: Actor) -> None:
    bought = []
    for slot in RANKED_SLOTS:
        bought += _bought_rank_levels(getattr(champion, slot.value), slot, level, getattr(ranks, slot.value), actor)
    if len(bought) > level:
        raise ComboError(f"{len(bought)} ability points spent, but level {level} has only {level}", actor=actor)
    if not learnable(bought, level):
        raise ComboError(f"These ranks can't all be learned by level {level}", actor=actor)


def learnable(rank_levels: list[int], level: int) -> bool:
    """Whether one point per level buys ranks with these level requirements: the one needing the highest level is
    bought at `level`, the next one a level before, and so on."""
    return all(needed <= level - index for index, needed in enumerate(sorted(rank_levels, reverse=True)))


def _bought_rank_levels(ability: ChampionAbility, slot: ActionType, level: int, rank: int, actor: Actor) -> list[int]:
    """The levels the ranks bought with points need; free ranks are always the lowest."""
    name = slot.value.upper()
    if rank > ability.maxrank:
        raise ComboError(f"{name} has {ability.maxrank} ranks, not {rank}", actor=actor)
    free = sum(1 for free_level in ability.free_rank_levels if free_level <= level)
    if rank < free:
        raise ComboError(f"{name} is rank {free} for free at level {level}, not {rank}", actor=actor)
    if len(ability.rank_levels) < rank:
        raise DataError(f"{name} has no level requirement for rank {rank}; reload the champion", actor=actor)
    bought = ability.rank_levels[free:rank]
    for index, needed in enumerate(bought, start=free + 1):
        if needed > level:
            raise ComboError(f"{name} rank {index} needs level {needed}, not {level}", actor=actor)
    return bought
