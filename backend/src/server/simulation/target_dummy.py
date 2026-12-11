"""The Practice Tool's target dummy (wiki Practice Tool, "Dummy"): a champion for all intents and purposes, so its
numbers can be measured in game. It never acts; items are its only equipment."""
from src.server.models.ability import ChampionAbility
from src.server.models.champion import NewChampion
from src.server.models.enums import AdaptiveType, Actor, RangeType, ResourceType, Stat
from src.server.models.image import Image
from src.server.models.passive import ChampionPassive
from src.server.models.request import DummySetup, V1Request
from src.server.models.rule import StatModifier
from src.server.simulation.character import Character
from src.server.simulation.exceptions import ComboError

DUMMY_CHAMPION_ID = "TargetDummy"


class DummyCharacter(Character):
    # It can't die: its health stops at 1 (the wiki compares it to Undying Rage). The damage still counts in full.
    min_health: float = 1


def target_dummy(setup: DummySetup) -> NewChampion:
    image = Image(full="", group="")
    # The Practice Tool's "+100 Max HP" and "+10 Resistances" grant bonus stats, so they are modifiers, not base stats.
    bonuses = [StatModifier(stat=stat, formula=str(value)) for stat, value in
               ((Stat.HP, setup.bonus_health), (Stat.ARMOR, setup.bonus_resistances), (Stat.MR, setup.bonus_resistances))
               if value]
    return NewChampion(
        key=DUMMY_CHAMPION_ID, name="Target Dummy", champion_id=DUMMY_CHAMPION_ID, patch="",
        range_type=RangeType.MELEE, adaptive_type=AdaptiveType.PHYSICAL, resource_type=ResourceType.NONE,
        hp=1000, hp_per_lvl=0, ad=0, ad_per_lvl=0, mana=0, mana_per_lvl=0, movementspeed=370,
        armor=0, armor_per_lvl=0, mr=0, mr_per_lvl=0, attackrange=175, hp_regen=0, hp_regen_per_lvl=0,
        mana_regen=0, mana_regen_per_lvl=0, attackspeed=0.66, attackspeed_ratio=0.66, attackspeed_per_lvl=0,
        attack_windup=0.3, windup_modifier=1, missile_speed=0,
        passive=ChampionPassive(name="Practice Tool settings", stats=bonuses, validated=True, image=image),
        q=_no_ability(), w=_no_ability(), e=_no_ability(), r=_no_ability(3), image=image)


def _no_ability(maxrank: int = 5) -> ChampionAbility:
    return ChampionAbility(name="", maxrank=maxrank, image=Image(full="", group=""))


def check_dummy_actions(request: V1Request) -> None:
    dummies = {actor for actor in (Actor.BLUE, Actor.RED) if getattr(request, actor).dummy}
    for index, action in enumerate(request.combo):
        if action.actor in dummies:
            raise ComboError("The target dummy can't act", action_index=index, actor=action.actor)
