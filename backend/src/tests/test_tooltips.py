import json
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI

import src.server.database as db
from src.server import errors
from src.server.models.enums import ActionType, Stat
from src.server.models.request import Rank
from src.server.models.summonerspell import Summonerspell
from src.server.routes import simulation
from src.server.simulation.character import Character
from src.server.tooltips import (TooltipValues, ability_tooltips, format_value, item_tooltip, render, resolver,
                                 summonerspell_tooltip)
from src.tests.test_errors import send


def values(**known: float):
    return lambda script, name: known.get(name)


def plain(tooltip) -> list[str]:
    """Each line as text, a styled segment as <style>text</>."""
    return ["".join(f"[{segment.icon}]" if segment.icon else f"<{segment.style}>{segment.text}</>" if segment.style
                    else segment.text for segment in line) for line in tooltip.lines]


class TestRender:

    def test_tags_become_styles_and_breaks_lines(self):
        tooltip = render("Deals <magicDamage>@Damage@ magic damage</magicDamage>.<br><br>Then <status>Stuns</status>.",
                         {}, values(Damage=120))

        assert plain(tooltip) == ["Deals <magicDamage>120 magic damage</>.", "", "Then <status>Stuns</>."]

    def test_sections_become_paragraphs_without_empty_ones(self):
        tooltip = render("<section></section><section>%i:scaleAP% <attention>@FlatMagicDamageMod@</attention> Ability "
                         "Power</section><section></section><section><flavorText></flavorText></section>",
                         {}, values(FlatMagicDamageMod=105))

        assert plain(tooltip) == ["[scaleAP] <attention>105</> Ability Power"]

    def test_a_factor_and_a_negative_one_scale_the_value(self):
        tooltip = render("@Heal*100@% and @Slow*-100@%", {}, values(Heal=0.17, Slow=-0.3))

        assert plain(tooltip) == ["17% and 30%"]

    def test_a_value_only_the_game_knows_is_marked_next_to_known_ones(self):
        line = render("Every @f1@ seconds, for @Duration@ seconds", {}, values(Duration=2)).lines[0]

        assert [(segment.text, segment.unknown) for segment in line] == [
            ("Every ", False), ("?", True), (" seconds, for 2 seconds", False)]

    def test_riots_decimals_dont_hide_the_value(self):
        assert plain(render("resets to @CooldownResetValue.01@s", {}, values(CooldownResetValue=1.5))) == ["resets to 1.5s"]

    def test_a_match_statistic_is_left_out(self):
        tooltip = render("Heals @Heal@.<br><hr><br>Total Healing: <healing>@f1@</healing><br>Souls: @f5@ / @f6@",
                         {}, values(Heal=50))

        assert plain(tooltip) == ["Heals 50."]

    def test_an_include_is_filled_in_with_its_own_placeholders(self):
        strings = {"item_cooldown": "(@Cooldown@s)"}

        assert plain(render("<active>Time Stop</active> {{ Item_Cooldown }}", strings, values(Cooldown=120))) == [
            "<active>Time Stop</> (120s)"]

    def test_a_variant_is_picked_by_its_value_or_the_first_stands_in(self):
        strings = {"spell_khazixq_tooltip_0": "slash", "spell_khazixq_tooltip_1": "evolved slash"}
        tooltip = "{{Spell_KhazixQ_Tooltip_@IsEvolved@}}"

        assert plain(render(tooltip, strings, values(IsEvolved=1))) == ["evolved slash"]
        assert plain(render(tooltip, strings, values())) == ["slash"]

    def test_an_unknown_include_leaves_nothing(self):
        assert plain(render("killed by {{Spell_DariusR_Name}}.", {}, values())) == ["killed by ."]

    def test_list_entries_start_lines_with_a_bullet(self):
        assert plain(render("Grants:<ul><li>one</li><li>two</li></ul>", {}, values())) == [
            "Grants:", "", "• one", "• two"]

    @pytest.mark.parametrize("value, text", [(426.4, "426"), (45.55, "45.5"), (0.333, "0.33"), (2.5, "2.5"),
                                             (-0.001, "0"), (120.0, "120")])
    def test_numbers_are_rounded_like_a_tooltip(self, value, text):
        assert format_value(value) == text


@pytest.fixture
def darius(load_champion):
    def _darius(points: dict, **tooltips: str) -> Character:
        champion = load_champion("darius")
        for slot, tooltip in tooltips.items():
            getattr(champion, slot).tooltip = tooltip
        return Character(champion, 11, Rank(**({"q": 0, "w": 0, "e": 0, "r": 0} | points)), [])
    return _darius


class TestBuildNumbers:

    def test_an_ability_shows_its_rank_with_the_builds_stats(self, darius):
        character = darius({"q": 5}, q="@BladeDamage@")

        blade = 170 + 1.4 * character.get_stat(Stat.AD)
        assert plain(ability_tooltips(character, None)["q"]) == [format_value(blade)]

    def test_an_ability_without_points_shows_rank_1(self, darius):
        character = darius({"q": 1}, r="@RBaseDamage@")

        assert plain(ability_tooltips(character, None)["r"]) == ["125"]

    def test_another_spells_value_is_found_in_the_slot_that_has_it(self, darius):
        character = darius({"q": 1}, passive="@spell.DariusNoxianTacticsONH:RBaseDamage@")

        assert plain(ability_tooltips(character, None)["passive"]) == ["125"]

    def test_a_shop_item_shows_its_values_and_stats_though_it_isnt_bought(self, darius, load_item):
        character = darius({"q": 1})
        sheen = load_item("sheen")
        sheen.tooltip = "%i:scaleCooldown% @AbilityHasteMod@ Ability Haste<br>Deals @SpellbladeDamage@ bonus damage"

        assert plain(item_tooltip(character, None, sheen)) == [
            "[scaleCooldown] 10 Ability Haste", f"Deals {format_value(character.get_base_stat(Stat.AD))} bonus damage"]

    def test_a_summoner_spell_scales_with_the_level(self, darius):
        with open("src/tests/static/test_group/summonerspells/ignite.json", encoding="utf-8") as f:
            ignite = Summonerspell.parse_obj(json.load(f))
        ignite.ability.tooltip = "@TooltipTrueDamageCalculation@ true damage"

        assert plain(summonerspell_tooltip(darius({"q": 1}), None, ignite)) == ["300 true damage"]

    def test_an_upgrade_reads_its_base_spells_and_pets_values_as_its_own(self, darius):
        with open("src/tests/static/test_group/summonerspells/ignite.json", encoding="utf-8") as f:
            primal = Summonerspell.parse_obj(json.load(f))
        primal.ability.values |= {"SecondPVPDamage": "40", "AvatarDamageCD": "10"}
        primal.ability.tooltip = "@spell.SummonerSmite:SecondPVPDamage@ damage, @item.1103:AvatarDamageCD@ seconds"

        assert plain(summonerspell_tooltip(darius({"q": 1}), None, primal)) == ["40 damage, 10 seconds"]

    def test_a_broken_formula_reads_as_unknown(self, darius):
        character = darius({"q": 1})
        resolve = resolver(character, None, ActionType.I1, TooltipValues(character, ActionType.I1, {"Broken": "1 +"}))

        assert resolve(None, "Broken") is None


def test_the_route_renders_one_sides_abilities_and_every_object_of_the_patch(monkeypatch, load_champion,
                                                                             load_item):
    darius = load_champion("darius")
    darius.q.tooltip = "@BladeDamage@"
    sheen = load_item("sheen")
    sheen.tooltip = "@AbilityHasteMod@"
    monkeypatch.setattr(simulation, "get_required_champion", AsyncMock(return_value=darius))
    monkeypatch.setattr(db, "fetch_items_by_patch", AsyncMock(return_value=[sheen]))
    monkeypatch.setattr(db, "fetch_runes_by_patch", AsyncMock(return_value=[]))
    monkeypatch.setattr(db, "fetch_summonerspells_by_patch", AsyncMock(return_value=[]))
    app = FastAPI()
    errors.add_error_handlers(app)
    app.include_router(simulation.router, prefix="/simulation")
    side = {"champion_id": "darius", "level": 6, "ability_points": {"q": 1, "w": 0, "e": 0, "r": 0}}

    response = send(app, "POST", "/simulation/tooltips", json={"blue": side, "red": side, "actor": "red",
                                                                "patch": "16.23.1"})

    assert response.status_code == 200
    assert set(response.json()["abilities"]) == {"q"}
    assert response.json()["items"][str(sheen.id)]["lines"] == [[{"text": "10", "style": None, "icon": None,
                                                                   "unknown": False}]]
