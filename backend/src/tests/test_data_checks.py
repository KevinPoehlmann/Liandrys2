import glob
import json

import pytest
from pydantic import ValidationError

from src.server.models.champion import Champion
from src.server.models.enums import Comparison, RuleActionType, Stat, Target, Trigger
from src.server.models.item import Item
from src.server.models.missile import Missile
from src.server.models.pet import PetRecord
from src.server.models.rule import Condition, DamageAction, DamageProps, Rule, SlowedWhile, StatModifier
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


def test_a_pet_whose_record_is_not_loaded_yet_is_warned(load_champion):
    annie = load_champion("annie")
    tibbers = annie.r.pets[0]
    annie.r.pets.append(tibbers.copy(update={"name": "loaded", "character": "loaded"}))
    annie.pet_records = {"loaded": PetRecord(**dict.fromkeys(PetRecord.__fields__, 1))}
    tibbers.character = "annietibbers"

    assert static_warnings(annie) == ["Pet 'tibbers': no record of 'annietibbers' yet; the next loader run fetches it, "
                                      "until then its stats without a formula are 0"]


def test_buffs_nobody_defines_are_warned():
    champion = riven()
    known = champion.r.buffs[0].name
    champion.q.stages[0].rules.append(damage(f"stacks_{known} + target_stacks_typo + elapsed_other"))

    assert static_warnings(champion) == ["Q: formulas read buffs nobody here defines (0 then, a typo?): other, typo"]


def test_stack_decay_on_a_single_stack_buff_is_warned():
    champion = riven()
    buff = champion.r.buffs[0]
    buff.stack_decay, buff.max_stacks = "1", 1

    assert static_warnings(champion) == [f"R: {buff.name}: stack_decay does nothing with max_stacks 1, "
                                         "the only stack ends with the duration"]


def thornmail() -> Item:
    return load("src/tests/static/test_group/items/thornmail.json")


def nidalee() -> Champion:
    return load("src/tests/static/test_group/champions/nidalee.json")


def test_defensive_rules_run():
    item = thornmail()
    item.passives[0].rules[0].actions[0].props.amount = "NoSuchValue"

    assert "NoSuchValue" in dry_run(item)[item.name]


def test_an_ability_without_stages_runs_its_rules():
    champion = riven()
    champion.e.stages = []
    champion.e.rules = [damage("NoSuchValue").copy(update={"trigger": Trigger.ON_HIT})]

    assert "NoSuchValue" in dry_run(champion)["E"]


def test_a_new_error_in_a_container_that_failed_before_is_an_error():
    stored = riven()
    stored.q.stages[0].rules.append(damage("OldTypo"))
    merged = riven()
    merged.q.stages[0].rules.append(damage("NewTypo"))

    found = check(stored, merged)

    assert len(found.errors) == 1 and "NewTypo" in found.errors[0]


def test_an_extra_ability_runs_every_rank_of_its_rank_from_slot():
    champion = nidalee()
    takedown = champion.extra_abilities[0]
    takedown.maxrank = 3
    takedown.stages[0].rules.append(damage("1 / (rank - 4)"))  # a stat would fail the setup run already: snapshots read all

    assert dry_run(champion)["extra 'takedown'"].startswith("rank 4")


def test_an_unranked_ability_runs_once_and_by_rank_fails_there():
    champion = riven()
    champion.q.unranked = True

    error = dry_run(champion)["Q"]

    assert not error.startswith("rank") and "by_rank needs 1 values" in error


def test_rank_from_must_be_a_ranked_slot():
    data = nidalee().dict()
    data["extra_abilities"][0]["rank_from"] = "passive"

    with pytest.raises(ValidationError, match="rank_from must be"):
        Champion.parse_obj(data)


def test_buffs_read_through_named_values_are_warned():
    champion = riven()
    champion.q.values = champion.q.values | {"Stacks": "stacks_RivenTypo"}
    champion.q.stages[0].rules.append(damage("Stacks"))

    assert static_warnings(champion) == ["Q: formulas read buffs nobody here defines (0 then, a typo?): RivenTypo"]


def test_references_that_do_nothing_are_warned():
    champion = riven()
    buff = champion.r.buffs[0]
    champion.q.rules = [damage("1", outcome="hitt"), damage("1").copy(update={"for_each": "no_such_input"})]
    buff.slowed_while = [SlowedWhile(buff="no_such_buff", rate=0.5)]

    warnings = static_warnings(champion)

    assert [warning.split(":")[0] for warning in warnings] == ["Q", "Q", "R"]
    assert "'hitt'" in warnings[0] and "'no_such_input'" in warnings[1] and "'no_such_buff'" in warnings[2]


@pytest.mark.parametrize("duration", ["0", "0.0", " 0"])
def test_a_buff_lasting_0_seconds_is_warned(duration):
    # The old way to write an endless buff; endless is "inf" now.
    champion = riven()
    champion.r.buffs[0].duration = duration

    warnings = static_warnings(champion)

    assert len(warnings) == 1 and warnings[0].startswith("R: ") and "'inf'" in warnings[0]


def test_the_cooldown_check_keeps_containers_apart():
    champion = riven()
    champion.w.cooldown = "BaseCD + q.Extra + passive.Bonus"
    champion.w.values = champion.w.values | {"BaseCD": "10"}
    champion.q.values = champion.q.values | {"Extra": "BaseCD", "BaseCD": "cooldown_multiplier"}

    assert [warning.split(":")[0] for warning in static_warnings(champion)] == ["W"]


def test_the_cooldown_check_follows_the_passive():
    champion = riven()
    champion.w.cooldown = "passive.Bonus"
    champion.passive.values = champion.passive.values | {"Bonus": "2 * cooldown_multiplier"}

    assert [warning.split(":")[0] for warning in static_warnings(champion)] == ["W"]


def test_a_cooldown_that_divides_the_haste_back_out_is_not_warned():
    champion = riven()
    champion.w.cooldown = "HastedCD / cooldown_multiplier"
    champion.w.values = champion.w.values | {"HastedCD": "by_rank(10, 9, 8, 7, 6) * cooldown_multiplier"}

    assert static_warnings(champion) == []


def test_a_cooldown_the_check_cannot_evaluate_stays_warned():
    champion = riven()
    champion.w.cooldown = "Missing * cooldown_multiplier / cooldown_multiplier"

    assert [warning.split(":")[0] for warning in static_warnings(champion)] == ["W"]


def test_a_missile_the_champion_lacks_is_warned(load_champion):
    veigar = load_champion("veigar")
    veigar.missiles = {"VeigarR": Missile(movement="FixedSpeedMovement", speed=500)}
    veigar.q.stages[0].rules[0].missile = "VeigarQMissile"
    veigar.q.stages[0].rules[0].speed = "2200"
    veigar.r.stages[0].rules[0].speed = "500"

    assert static_warnings(veigar) == [
        "Q: no missile 'VeigarQMissile' in this patch (only champions have missiles; the simulation stops on it)",
        "Q: missile 'VeigarQMissile' replaces the rule's speed formulas, which are ignored",
        "R: missile 'VeigarR' replaces the rule's speed formulas, which are ignored"]


def test_an_attack_missile_the_champion_lacks_is_warned(load_champion):
    nidalee = load_champion("nidalee")
    next(buff for buff in nidalee.r.buffs if buff.name == "cougar").attack_missile = "NidaleeRocket"

    assert ("R: no missile 'NidaleeRocket' in this patch (only champions have missiles; the simulation stops on it)"
            in static_warnings(nidalee))


def test_a_stage_is_cast_although_its_conditions_fail():
    # The dummy carries no buffs, so Gravitum Q's "slowed target" would never hold; its rules must still be checked.
    champion = riven()
    champion.q.stages[0].conditions = [Condition(actor=Target.TARGET, key="stacks_nothing", comparison=Comparison.GE, value="1")]
    champion.q.stages[0].rules.append(damage("NoSuchValue"))

    assert "NoSuchValue" in dry_run(champion)["Q"]


def test_a_broken_stage_condition_fails():
    champion = riven()
    champion.q.stages[0].conditions = [Condition(actor=Target.SELF, key="NoSuchValue", comparison=Comparison.GE, value="1")]

    assert "NoSuchValue" in dry_run(champion)["Q"]


def test_a_save_that_repairs_a_broken_setup_is_no_error():
    # The broken stored setup hid how Q did before, so Q's failure can't count as new.
    stored = riven()
    stored.passive.stats = [*stored.passive.stats, StatModifier(stat=Stat.HP, formula="BrokenByPatch")]
    stored.q.stages[0].rules.append(damage("AlsoBroken"))
    merged = stored.copy(deep=True)
    merged.passive.stats = merged.passive.stats[:-1]

    found = check(stored, merged)

    assert found.errors == []
    assert found.warnings[0].startswith("Fails, unknown whether before this save") and "AlsoBroken" in found.warnings[0]


def test_an_old_failure_at_another_tick_stays_old():
    # More attack speed moves the on-hit failure to another tick.
    stored = riven()
    stored.q.rules = [*stored.q.rules, damage("OldTypo").copy(update={"trigger": Trigger.ON_HIT})]
    merged = stored.copy(deep=True)
    merged.passive.stats = [*merged.passive.stats, StatModifier(stat=Stat.ATTACKSPEED_P, formula="0.5")]

    found = check(stored, merged)

    assert found.errors == [] and "OldTypo" in found.warnings[0]


def test_extra_ability_keys_dont_pass_for_the_fixed_labels():
    # A failing extra keyed "setup" used to stop the check, so the extras after it went unchecked.
    champion = nidalee()
    takedown, _, swipe = champion.extra_abilities
    takedown.key = "setup"
    for buff in champion.r.buffs:
        buff.replaces = {slot: "setup" if key == "takedown" else key for slot, key in buff.replaces.items()}
    for extra in (takedown, swipe):
        extra.stages[0].rules.append(damage("NoSuchValue"))

    assert list(dry_run(champion)) == ["extra 'setup'", "extra 'swipe'"]


def gunblade() -> Item:
    return load("src/tests/static/test_group/items/hextech_gunblade.json")


def test_an_item_cooldown_reading_the_haste_factor_is_not_warned():
    # Items get no ability haste (cooldown_multiplier is 1 there), so nothing is applied twice.
    item = gunblade()
    item.active.cooldown = "Cooldown * cooldown_multiplier"

    assert static_warnings(item) == []


def test_item_containers_read_each_others_values():
    # Like the simulation: one passive reads a value the other passive defines.
    item = load("src/tests/static/test_group/items/blade_of_the_ruined_king.json")
    first, second = item.passives
    first.rules.append(damage("SiblingValue"))
    second.values = second.values | {"SiblingValue": "stacks_typo"}

    assert static_warnings(item) == [f"{item.name} {first.name}: formulas read buffs nobody here defines "
                                     "(0 then, a typo?): typo"]


def test_a_missile_with_zero_speed_formulas_is_not_warned(load_champion):
    veigar = load_champion("veigar")
    veigar.missiles = {"VeigarR": Missile(movement="FixedSpeedMovement", speed=500)}
    veigar.r.stages[0].rules[0].speed = "0.0"

    assert not any("replaces the rule's speed" in warning for warning in static_warnings(veigar))
