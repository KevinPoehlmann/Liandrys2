from types import SimpleNamespace

import pytest

from src.server.models.enums import ActionType, Actor, ItemClass, Role, Stat, StatMode
from src.server.models.item import Item, ItemRequirements
from src.server.models.passive import ItemPassive
from src.server.models.request import Rank
from src.server.models.rule import StatModifier
from src.server.simulation.character import Character
from src.server.simulation.exceptions import ComboError
from src.server.simulation.role_quest import check_role_quest


def reward(load_item, role: Role, pet: str | None = None) -> Item:
    return load_item("sheen").copy(update={"name": f"{role.value} reward", "class_": ItemClass.ROLE_QUEST, "role": role,
                                           "pet": pet, "stats": {}, "passives": []})


def smite(key: str = "SummonerSmite", pet: str | None = None) -> SimpleNamespace:
    upgrade_of = None if key == "SummonerSmite" else "SummonerSmite"
    name = {"SummonerSmite": "Smite", "S5_SummonerSmitePlayerGanker": "Unleashed Smite"}.get(key, "Primal Smite")
    return SimpleNamespace(key=key, name=name, upgrade_of=upgrade_of, pet=pet, base_key=upgrade_of or key)


UNLEASHED = "S5_SummonerSmitePlayerGanker"
PRIMAL = "SummonerSmiteAvatarDefensive"


def boots(load_item) -> Item:
    return load_item("sheen").copy(update={"name": "Boots", "class_": ItemClass.BOOTS, "passives": []})


def seventh(item: Item) -> list[Item | None]:
    return [None] * 6 + [item]


class TestCheck():

    def test_a_build_without_a_quest_passes(self, load_item):
        check_role_quest(18, [load_item("sheen")], None, [], Actor.BLUE)

    def test_levels_above_18_need_the_top_lane_reward(self, load_item):
        check_role_quest(20, [], reward(load_item, Role.TOP), [], Actor.BLUE)
        with pytest.raises(ComboError, match="Level 19 needs the top lane quest's reward"):
            check_role_quest(19, [], reward(load_item, Role.MID), [], Actor.BLUE)

    def test_the_seventh_slot_takes_boots_with_the_bot_lane_reward(self, load_item):
        check_role_quest(10, seventh(boots(load_item)), reward(load_item, Role.BOT), [], Actor.BLUE)
        with pytest.raises(ComboError, match="needs the bot lane quest's reward"):
            check_role_quest(10, seventh(boots(load_item)), reward(load_item, Role.MID), [], Actor.BLUE)
        with pytest.raises(ComboError, match="Sheen isn't boots"):
            check_role_quest(10, seventh(load_item("sheen")), reward(load_item, Role.BOT), [], Actor.BLUE)

    def test_the_jungle_reward_comes_with_its_pets_primal_smite(self, load_item):
        mosstomper = reward(load_item, Role.JUNGLE, pet="1103")

        check_role_quest(10, [], mosstomper, [None, smite(PRIMAL, pet="1103")], Actor.BLUE)
        with pytest.raises(ComboError, match="jungle reward needs Primal Smite"):
            check_role_quest(10, [], mosstomper, [smite()], Actor.BLUE)
        with pytest.raises(ComboError, match="belong to different pets"):
            check_role_quest(10, [], mosstomper, [smite("SummonerSmiteAvatarOffensive", pet="1101")], Actor.BLUE)

    def test_primal_smite_needs_the_jungle_reward(self, load_item):
        with pytest.raises(ComboError, match="Primal Smite needs the jungle quest's reward"):
            check_role_quest(10, [], None, [smite(PRIMAL, pet="1103")], Actor.BLUE)

    def test_unleashed_smite_needs_a_pet(self, load_item):
        pet = load_item("sheen").copy(update={"requirements": ItemRequirements(summoner_spell="SummonerSmite")})

        check_role_quest(10, [pet], None, [smite(UNLEASHED)], Actor.BLUE)
        with pytest.raises(ComboError, match="Unleashed Smite needs a jungle pet in the items"):
            check_role_quest(10, [load_item("sheen")], None, [smite(UNLEASHED)], Actor.BLUE)

    def test_the_role_quest_slot_takes_only_rewards(self, load_item):
        with pytest.raises(ComboError, match="Sheen isn't a role quest reward"):
            check_role_quest(10, [], load_item("sheen"), [], Actor.BLUE)

    def test_a_reward_cant_sit_in_the_inventory(self, load_item):
        with pytest.raises(ComboError, match="belongs in the role quest slot"):
            check_role_quest(10, [reward(load_item, Role.MID)], None, [], Actor.BLUE)


class TestRewardInTheSimulation():

    def test_the_mid_lane_reward_raises_bonus_ad_and_ap(self, load_champion, load_item):
        # +8 % bonus AD and +8 % AP, the item's value BonusADAP (16.23).
        passive = ItemPassive(name="Mid Lane Quest Reward", validated=True, stats=[
            StatModifier(stat=Stat.AD, formula="BonusADAP", mode=StatMode.PERCENT),
            StatModifier(stat=Stat.AP, formula="BonusADAP", mode=StatMode.PERCENT)])
        mid = reward(load_item, Role.MID).copy(update={"values": {"BonusADAP": "0.08"}, "passives": [passive]})
        items = [load_item("hextech_gunblade")]  # AD and AP
        rank = Rank(q=1, w=1, e=1, r=1)

        without = Character(load_champion("vayne"), 6, rank, items)
        with_reward = Character(load_champion("vayne"), 6, rank, items, role_quest=mid)

        assert with_reward.item_slots[ActionType.ROLE_QUEST] is mid
        for stat in (Stat.AD, Stat.AP):
            assert without._get_bonus_stat(stat) > 0
            assert with_reward._get_bonus_stat(stat) == pytest.approx(without._get_bonus_stat(stat) * 1.08)
