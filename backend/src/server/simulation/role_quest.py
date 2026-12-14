"""What a completed role quest allows in a build. Its reward is an item in the role quest slot: the top lane's raises
the level cap to 20, the bot lane's moves the boots into a slot of their own (i7), the jungle's comes with Primal Smite:
the pet has grown into it. The items that need a quest (tier 3 boots, Bounty of Worlds) are checked with the other item
rules (equipment.py)."""
from src.server.models.enums import LEVEL_CAP, Actor, ItemClass, Role
from src.server.models.item import Item
from src.server.models.summonerspell import Summonerspell
from src.server.simulation.exceptions import ComboError


BOOTS_SLOT = 6  # i7
SMITE = "SummonerSmite"


def check_role_quest(level: int, items: list[Item | None], role_quest: Item | None,
                     summonerspells: list[Summonerspell | None], actor: Actor) -> None:
    if role_quest and role_quest.class_ != ItemClass.ROLE_QUEST:
        raise ComboError(f"{role_quest.name} isn't a role quest reward", actor=actor)
    if reward := next((item for item in items if item and item.class_ == ItemClass.ROLE_QUEST), None):
        raise ComboError(f"{reward.name} belongs in the role quest slot", actor=actor)
    role = role_quest.role if role_quest else None
    if error := _smite_error(items, role_quest if role == Role.JUNGLE else None, summonerspells):
        raise ComboError(error, actor=actor)
    if level > LEVEL_CAP and role != Role.TOP:
        raise ComboError(f"Level {level} needs the top lane quest's reward (level cap {LEVEL_CAP})", actor=actor)
    boots = items[BOOTS_SLOT] if len(items) > BOOTS_SLOT else None
    if boots and role != Role.BOT:
        raise ComboError("The 7th item slot needs the bot lane quest's reward", actor=actor)
    if boots and boots.class_ != ItemClass.BOOTS:
        raise ComboError(f"{boots.name} isn't boots; the 7th item slot takes only boots", actor=actor)


def _smite_error(items: list[Item | None], reward: Item | None, summonerspells: list[Summonerspell | None]) -> str | None:
    """Smite grows with its pet: Unleashed Smite once the pet has eaten enough, Primal Smite when it's fully grown, which
    completes the jungle quest. A pet item is one that needs Smite."""
    smite = next((spell for spell in summonerspells if spell and spell.base_key == SMITE), None)
    if reward:
        if not (smite and smite.pet):
            return f"{reward.name} needs Primal Smite"
        if smite.pet != reward.pet:
            return f"{reward.name} and this Primal Smite belong to different pets"
    elif smite and smite.pet:
        return f"{smite.name} needs the jungle quest's reward"
    if smite and smite.upgrade_of and not smite.pet and not any(item and item.requirements.summoner_spell == SMITE
                                                                for item in items):
        return f"{smite.name} needs a jungle pet in the items"
    return None
