from types import SimpleNamespace

import pytest

from src.server.models.enums import Actor, ItemClass, Role
from src.server.models.item import Item, ItemRequirements
from src.server.models.passive import ItemPassive
from src.server.models.request import DummySetup, Rank
from src.server.models.rule import Buff
from src.server.models.summonerspell import Summonerspell
from src.server.simulation.character import Character
from src.server.simulation.equipment import check_equipment
from src.server.simulation.exceptions import ComboError, DataError
from src.server.simulation.target_dummy import target_dummy


SPELLBLADE = "{a8cc7371}"


def item(load_item, name: str = "Sheen", **update) -> Item:
    return load_item("sheen").copy(update={"name": name, "passives": [], **update})


def needing(load_item, **requirements) -> Item:
    return item(load_item, "Locked", requirements=ItemRequirements(**requirements))


def reward(load_item, role: Role) -> Item:
    return item(load_item, f"{role.value} reward", class_=ItemClass.ROLE_QUEST, role=role)


def spell(key: str, name: str, upgrade_of: str | None = None) -> Summonerspell:
    return SimpleNamespace(key=key, name=name, upgrade_of=upgrade_of, pet=None, base_key=upgrade_of or key)


UNLEASHED = spell("S5_SummonerSmitePlayerGanker", "Unleashed Smite", "SummonerSmite")


class TestGroups():

    def test_a_group_takes_as_many_items_as_its_limit(self, load_champion, load_item):
        sheen = item(load_item, limit_groups={SPELLBLADE: 1})
        trinity = item(load_item, "Trinity Force", limit_groups={SPELLBLADE: 1, "3078": 1})

        check_equipment(load_champion("vayne"), 10, [sheen, None], None, [], Actor.BLUE)
        with pytest.raises(ComboError, match="Only 1 of Sheen, Trinity Force per build"):
            check_equipment(load_champion("vayne"), 10, [sheen, trinity], None, [], Actor.BLUE)

    def test_the_same_legendary_twice_names_it_once(self, load_champion, load_item):
        trinity = item(load_item, "Trinity Force", limit_groups={"3078": 1})

        with pytest.raises(ComboError, match="Only 1 Trinity Force per build"):
            check_equipment(load_champion("vayne"), 10, [trinity, trinity], None, [], Actor.BLUE)

    def test_items_without_groups_stack(self, load_champion, load_item):
        check_equipment(load_champion("vayne"), 10, [item(load_item)] * 6, None, [], Actor.BLUE)

    def test_the_dummy_keeps_the_group_limits_but_needs_nothing(self, load_item):
        dummy = target_dummy(DummySetup())
        bound = needing(load_item, champion="Gangplank", level=9)
        trinity = item(load_item, "Trinity Force", limit_groups={"3078": 1})

        check_equipment(dummy, 1, [bound], None, [], Actor.RED)
        with pytest.raises(ComboError, match="Only 1 Trinity Force"):
            check_equipment(dummy, 1, [trinity, trinity], None, [], Actor.RED)


class TestRequirements():

    def test_a_champions_item_only_for_that_champion(self, load_champion, load_item):
        # CommunityDragon writes "FiddleSticks", Data Dragon's id is "Fiddlesticks".
        check_equipment(load_champion("vayne"), 10, [needing(load_item, champion="vAyNe")], None, [], Actor.BLUE)
        with pytest.raises(ComboError, match="Locked is only for Gangplank"):
            check_equipment(load_champion("vayne"), 10, [needing(load_item, champion="Gangplank")], None, [],
                            Actor.BLUE)

    def test_tier_3_boots_need_the_mid_lane_reward(self, load_champion, load_item):
        boots = needing(load_item, role_quest=Role.MID)

        check_equipment(load_champion("vayne"), 10, [boots], reward(load_item, Role.MID), [], Actor.BLUE)
        with pytest.raises(ComboError, match="Locked needs the mid lane quest's reward"):
            check_equipment(load_champion("vayne"), 10, [boots], reward(load_item, Role.BOT), [], Actor.BLUE)
        with pytest.raises(ComboError, match="needs the support quest's reward"):
            check_equipment(load_champion("vayne"), 10, [needing(load_item, role_quest=Role.SUPPORT)], None, [],
                            Actor.BLUE)

    def test_jungle_items_need_smite(self, load_champion, load_item):
        pet = needing(load_item, summoner_spell="SummonerSmite")

        check_equipment(load_champion("vayne"), 1, [pet], None, [spell("SummonerSmite", "Smite"), None], Actor.BLUE)
        check_equipment(load_champion("vayne"), 1, [pet], None, [UNLEASHED], Actor.BLUE)
        with pytest.raises(ComboError, match="Locked needs the summoner spell Smite"):
            check_equipment(load_champion("vayne"), 1, [pet], None, [spell("SummonerFlash", "Flash")], Actor.BLUE)

    def test_the_jungle_reward_replaced_the_pet(self, load_champion, load_item):
        pet = needing(load_item, summoner_spell="SummonerSmite")
        smite = [spell("SummonerSmite", "Smite")]

        with pytest.raises(ComboError, match="The jungle quest's reward replaced Locked"):
            check_equipment(load_champion("vayne"), 10, [pet], reward(load_item, Role.JUNGLE), smite, Actor.BLUE)

    def test_elixirs_need_level_9(self, load_champion, load_item):
        check_equipment(load_champion("vayne"), 9, [needing(load_item, level=9)], None, [], Actor.BLUE)
        with pytest.raises(ComboError, match="Locked needs level 9"):
            check_equipment(load_champion("vayne"), 8, [needing(load_item, level=9)], None, [], Actor.BLUE)

    def test_runaans_only_for_ranged_champions(self, load_champion, load_item):
        check_equipment(load_champion("vayne"), 10, [needing(load_item, ranged=True)], None, [], Actor.BLUE)
        with pytest.raises(ComboError, match="Locked is only for ranged champions"):
            check_equipment(load_champion("darius"), 10, [needing(load_item, ranged=True)], None, [], Actor.RED)


def test_a_summoner_spell_fits_in_one_slot_only(load_champion):
    flash = spell("SummonerFlash", "Flash")

    with pytest.raises(ComboError, match="Flash is in both summoner spell slots"):
        check_equipment(load_champion("vayne"), 10, [], None, [flash, flash], Actor.BLUE)


def test_an_upgrade_counts_as_its_base_spell(load_champion):
    with pytest.raises(ComboError, match="Smite and Unleashed Smite are both Smite"):
        check_equipment(load_champion("vayne"), 10, [], None, [spell("SummonerSmite", "Smite"), UNLEASHED], Actor.BLUE)


class TestDuplicateItems():

    def passive_with_buff(self) -> ItemPassive:
        return ItemPassive(name="Sting", validated=True, buffs=[Buff(name="Sting", duration="2")])

    def test_two_copies_of_an_item_share_its_buff(self, load_champion, load_item):
        bow = item(load_item, "Recurve Bow", passives=[self.passive_with_buff()])

        character = Character(load_champion("vayne"), 10, Rank(q=1, w=1, e=1, r=1), [bow, bow])

        assert [passive.name for passive, _ in character.equipment_passives] == ["Sting", "Sting"]  # both proc

    def test_two_items_defining_one_buff_stay_an_error(self, load_champion, load_item):
        bow = item(load_item, "Recurve Bow", passives=[self.passive_with_buff()])
        other = bow.copy(update={"item_id": "9999"})

        with pytest.raises(DataError, match="Buff 'Sting' is defined twice"):
            Character(load_champion("vayne"), 10, Rank(q=1, w=1, e=1, r=1), [bow, other])
