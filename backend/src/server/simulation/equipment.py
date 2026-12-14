"""What the shop allows in a build, checked before the fight like the role quest: the item groups' limits (one
Spellblade item, one pair of boots, every legendary once) and what an item requires. The target dummy has no
champion, quest or summoner spells of its own, so only the group limits hold for it."""
from src.server.models.champion import NewChampion
from src.server.models.enums import Actor, RangeType, Role
from src.server.models.item import Item
from src.server.models.summonerspell import Summonerspell
from src.server.simulation.exceptions import ComboError
from src.server.simulation.role_quest import SMITE
from src.server.simulation.target_dummy import DUMMY_CHAMPION_ID


def check_equipment(champion: NewChampion, level: int, items: list[Item | None], role_quest: Item | None,
                    summonerspells: list[Summonerspell | None], actor: Actor) -> None:
    held = [item for item in items if item]
    if error := _group_error(held) or _summonerspell_error(summonerspells):
        raise ComboError(error, actor=actor)
    if champion.champion_id == DUMMY_CHAMPION_ID:
        return
    for item in held:
        if error := _requirement_error(item, champion, level, role_quest, summonerspells):
            raise ComboError(error, actor=actor)


def _group_error(items: list[Item]) -> str | None:
    for group in dict.fromkeys(group for item in items for group in item.limit_groups):
        members = [item for item in items if group in item.limit_groups]
        limit = members[0].limit_groups[group]
        if len(members) > limit:
            names = list(dict.fromkeys(item.name for item in members))
            return f"Only {limit} {names[0]} per build" if len(names) == 1 else \
                f"Only {limit} of {', '.join(names)} per build"
    return None


def _summonerspell_error(summonerspells: list[Summonerspell | None]) -> str | None:
    spells = [spell for spell in summonerspells if spell]
    if len(spells) < 2 or spells[0].base_key != spells[1].base_key:
        return None
    if spells[0].key == spells[1].key:
        return f"{spells[0].name} is in both summoner spell slots"
    return f"{spells[0].name} and {spells[1].name} are both {spells[0].base_key.removeprefix('Summoner')}"


def _requirement_error(item: Item, champion: NewChampion, level: int, role_quest: Item | None,
                       summonerspells: list[Summonerspell | None]) -> str | None:
    needs = item.requirements
    if needs.champion and needs.champion.lower() != champion.champion_id.lower():
        return f"{item.name} is only for {needs.champion}"
    if needs.role_quest and not (role_quest and role_quest.role == needs.role_quest):
        return f"{item.name} needs the {_quest(needs.role_quest)} quest's reward"
    if needs.summoner_spell == SMITE and role_quest and role_quest.role == Role.JUNGLE:
        return f"The jungle quest's reward replaced {item.name}"  # the pet grew into the upgraded Smite and left
    if needs.summoner_spell and needs.summoner_spell not in {spell.base_key for spell in summonerspells if spell}:
        return f"{item.name} needs the summoner spell {needs.summoner_spell.removeprefix('Summoner')}"
    if level < needs.level:
        return f"{item.name} needs level {needs.level}"
    if needs.ranged and champion.range_type != RangeType.RANGED:
        return f"{item.name} is only for ranged champions"
    return None


def _quest(role: Role) -> str:
    return f"{role.value} lane" if role in (Role.TOP, Role.MID, Role.BOT) else role.value
