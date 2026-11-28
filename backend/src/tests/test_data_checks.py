import glob
import json

import pytest

from src.server.models.champion import Champion
from src.server.models.enums import RuleActionType, Stat, Target
from src.server.models.item import Item
from src.server.models.rule import DamageAction, DamageProps, Rule, StatModifier
from src.server.models.rune import Rune
from src.server.models.summonerspell import Summonerspell
from src.server.simulation.data_checks import check, dry_run, static_warnings


MODELS = {"champions": Champion, "items": Item, "runes": Rune, "summonerspells": Summonerspell}
TEST_GROUP = sorted(glob.glob("src/tests/static/test_group/*/*.json"))


def load(path: str):
    with open(path, encoding="utf-8") as file:
        return MODELS[path.replace("\\", "/").split("/")[-2]].parse_obj(json.load(file))


def riven() -> Champion:
    return load("src/tests/static/test_group/champions/riven.json")


def damage(amount: str, outcome: str | None = None) -> Rule:
    return Rule(outcome=outcome, actions=[DamageAction(type_=RuleActionType.DAMAGE,
                                                       props=DamageProps(target=Target.TARGET, amount=amount))])


@pytest.mark.parametrize("path", TEST_GROUP)
def test_the_test_group_passes(path):
    document = load(path)

    assert dry_run(document) == {}
    assert static_warnings(document) == []


def test_every_rank_runs():
    champion = riven()
    champion.q.stats = [StatModifier(stat=Stat.AD, formula="1 / (rank - 4)")]

    assert list(dry_run(champion)) == ["Q"]
    assert dry_run(champion)["Q"].startswith("rank 4:")


def test_every_outcome_runs():
    champion = riven()
    stage = champion.w.stages[0]
    stage.outcomes, stage.rules = ["hit", "miss"], [*stage.rules, damage("NoSuchValue", outcome="miss")]

    assert dry_run(champion)["W"].startswith("rank 1, outcome 'miss':")


def test_drafts_are_cast_too():
    champion = riven()
    champion.q.validated = False
    champion.q.stages[0].rules.append(damage("NoSuchValue"))

    assert "NoSuchValue" in dry_run(champion)["Q"]


def test_a_broken_setup_is_reported_once():
    champion = riven()
    champion.w.buffs = champion.q.buffs = [*champion.r.buffs]

    assert list(dry_run(champion)) == ["setup"]


def test_only_failures_the_save_brings_in_are_errors():
    stored = riven()
    stored.q.stages[0].rules.append(damage("OldTypo"))
    merged = stored.copy(deep=True)
    merged.w.stages[0].rules.append(damage("NewTypo"))

    found = check(stored, merged)

    assert len(found.errors) == 1 and found.errors[0].startswith("W: ") and "NewTypo" in found.errors[0]
    assert "OldTypo" in found.warnings[0]


def test_a_cooldown_hasted_through_a_named_value_is_warned():
    champion = riven()
    champion.w.cooldown = "q.HastedCD + 1"
    champion.q.values = champion.q.values | {"HastedCD": "Base * 2", "Base": "10 * cooldown_multiplier"}

    assert [warning.split(":")[0] for warning in static_warnings(champion)] == ["W"]


def test_buffs_nobody_defines_are_warned():
    champion = riven()
    known = champion.r.buffs[0].name
    champion.q.stages[0].rules.append(damage(f"stacks_{known} + target_stacks_typo + elapsed_other"))

    assert static_warnings(champion) == ["Q: formulas read buffs nobody here defines (0 then, a typo?): other, typo"]
