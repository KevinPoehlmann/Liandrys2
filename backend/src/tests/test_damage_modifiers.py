from collections import defaultdict

import pytest

from src.server.models.champion import Champion
from src.server.models.enums import (
    ActionType, Actor, Comparison, DamageSubType, EffectType, RuleActionType, Stat, StatMode, StatusType, Target, Trigger
)
from src.server.models.request import Action, Rank
from src.server.models.rule import (
    ApplyBuffAction, ApplyBuffProps, Buff, Condition, DamageAction, Rule, StatModifier, StatusAction, StatusProps
)
from src.server.simulation.buff_instance import BuffInstance
from src.server.simulation.character import Character
from src.server.simulation.components import ProcessedDamageProperties, QueueComponent
from src.server.simulation.simulation import Simulation


def with_buff(champion: Champion, buff: Buff, rule: Rule | None = None, stacks: str = "1") -> Champion:
    """The champion's passive holds the buff; the rule applies it, by default from the start."""
    champion.passive.buffs.append(buff)
    apply = ApplyBuffAction(type_=RuleActionType.APPLY_BUFF, props=ApplyBuffProps(buff=buff.name, target=Target.SELF, stacks=stacks))
    rule = rule or Rule(trigger=Trigger.ON_START)
    champion.passive.rules.append(rule.copy(update={"actions": [apply]}))
    return champion


def dealt(stat: Stat, value: str) -> Buff:
    return Buff(name="modifier", stats=[StatModifier(stat=stat, formula=value, mode=StatMode.FLAT)])


def true_q(champion: Champion) -> Champion:
    for rule in champion.q.stages[0].rules:
        for action in rule.actions:
            if isinstance(action, DamageAction):
                action.props.dmg_sub_type = DamageSubType.TRUE
    return champion


def character(champion: Champion) -> Character:
    return Character(champion, 6, Rank(q=3, w=1, e=1, r=1), [])


def hits_on_red(sim: Simulation, slot: ActionType) -> list[float]:
    return [result.value for event in sim.effect_list for result in event.result
            if result.source == slot and result.type_ == EffectType.DAMAGE and result.target == Actor.RED]


def combo(*slots: ActionType) -> list[Action]:
    return [Action(actor=Actor.BLUE, target=Actor.RED, action_type=slot) for slot in slots]


def q_damage(attacker: Champion, defender: Champion) -> float:
    sim = Simulation(character(attacker), character(defender))
    sim.do_combo(combo(ActionType.Q))
    return sum(hits_on_red(sim, ActionType.Q))


class TestDamageDealt():

    @pytest.mark.parametrize("true_damage, stat, factor", [
        (False, Stat.DAMAGE_DEALT_P, 0.65),
        (True, Stat.DAMAGE_DEALT_P, 1),  # Exhaust leaves true damage out
        (True, Stat.ALL_DAMAGE_DEALT_P, 0.65),  # Press the Attack doesn't
    ])
    def test_it_scales_the_damage_of_its_types(self, load_champion, true_damage, stat, factor):
        prepare = true_q if true_damage else (lambda champion: champion)
        plain = q_damage(prepare(load_champion("veigar")), load_champion("darius"))
        modified = q_damage(with_buff(prepare(load_champion("veigar")), dealt(stat, "-0.35")), load_champion("darius"))
        assert modified == pytest.approx(plain * factor)


    def test_sources_add_up(self, load_champion):
        champion = with_buff(load_champion("veigar"), Buff(name="modifier", stats=[
            StatModifier(stat=Stat.DAMAGE_DEALT_P, formula="-0.35"), StatModifier(stat=Stat.ALL_DAMAGE_DEALT_P, formula="0.08")]))
        plain = q_damage(load_champion("veigar"), load_champion("darius"))
        assert q_damage(champion, load_champion("darius")) == pytest.approx(plain * 0.73)


    @pytest.mark.parametrize("slot, modifier, factor", [
        (ActionType.Q, "-2", 0),  # never heals
        (ActionType.S1, "0.08", 1),  # Ignite and Smite ignore damage modifiers
    ])
    def test_factor_bounds_and_summoner_spells(self, load_champion, slot, modifier, factor):
        owner = character(with_buff(load_champion("veigar"), dealt(Stat.ALL_DAMAGE_DEALT_P, modifier)))
        owner.apply_buff("modifier", owner, 1, 0)
        assert Simulation._dealt_factor(DamageSubType.TRUE, slot, owner) == factor


    def test_the_dealers_modifiers_are_part_of_the_raw_damage(self, aatrox_with_items):
        # Mitigation is what resistances and the target's modifiers take away, so an amplification isn't negative mitigation.
        damage = ProcessedDamageProperties(value=100, flat_pen=0, percent_pen=0, dmg_sub_type=DamageSubType.TRUE, dealt_factor=1.08)
        assert aatrox_with_items._calculate_damage(damage) == pytest.approx((108, 108, 0))


PLATING = Buff(name="plating", duration="10", max_stacks=3, damage_block="30", against_trigger=True)


def bone_plating(champion: Champion) -> Champion:
    """After champion damage to health, the next 3 spells or attacks from that champion deal 30 less; 55 s cooldown."""
    champion.passive.buffs += [PLATING.copy(), Buff(name="plating_cooldown", duration="55")]
    champion.passive.rules.append(Rule(trigger=Trigger.ON_DAMAGE_TAKEN, conditions=[
        Condition(actor=Target.SELF, key="dealer_champion", comparison=Comparison.EQ, value="1"),
        Condition(actor=Target.SELF, key="health_damage", comparison=Comparison.GT, value="0"),
        Condition(actor=Target.SELF, key="stacks_plating_cooldown", comparison=Comparison.EQ, value="0"),
    ], actions=[
        ApplyBuffAction(type_=RuleActionType.APPLY_BUFF, props=ApplyBuffProps(buff="plating", target=Target.SELF, stacks="3")),
        ApplyBuffAction(type_=RuleActionType.APPLY_BUFF, props=ApplyBuffProps(buff="plating_cooldown", target=Target.SELF)),
    ]))
    return champion


class TestDamageBlock():

    def test_it_blocks_the_next_three_attacks_after_the_triggering_one(self, load_champion):
        attacks = combo(*[ActionType.BA] * 5)
        plain = Simulation(character(load_champion("veigar")), character(load_champion("darius")))
        plain.do_combo(attacks)
        plated = Simulation(character(load_champion("veigar")), character(bone_plating(load_champion("darius"))))
        plated.do_combo(attacks)

        reductions = [a - b for a, b in zip(hits_on_red(plain, ActionType.BA), hits_on_red(plated, ActionType.BA))]
        assert reductions == pytest.approx([0, 30, 30, 30, 0])


    def test_a_cast_is_blocked_once(self, load_champion):
        attacker = load_champion("veigar")
        rule = attacker.q.stages[0].rules[0]
        attacker.q.stages[0].rules.append(rule.copy(update={"delay": "0.2"}))
        defender = character(with_buff(load_champion("darius"), PLATING.copy(update={"duration": "inf"}), stacks="3"))
        sim = Simulation(character(attacker), defender)
        plain = Simulation(character(attacker), character(load_champion("darius")))

        sim.do_combo(combo(ActionType.Q))
        plain.do_combo(combo(ActionType.Q))

        reductions = [a - b for a, b in zip(hits_on_red(plain, ActionType.Q), hits_on_red(sim, ActionType.Q))]
        assert reductions == pytest.approx([30, 0])
        assert defender.get_buff_stacks("plating") == 2


    @pytest.mark.parametrize("against, blocked", [(None, 30), (Actor.RED, 30), (Actor.BLUE, 0)])
    def test_it_only_blocks_whom_it_was_triggered_by(self, aatrox_with_items, against, blocked):
        aatrox_with_items.active_buffs["plating"] = BuffInstance(Buff(name="plating", damage_block="30"), aatrox_with_items,
                                                                 ActionType.PASSIVE, 3, 0, None, against=against)
        _, results = aatrox_with_items._apply_damages([true_damage(100)], 30)
        assert results[0].value == 100 - blocked
        assert aatrox_with_items.get_buff_stacks("plating") == (3 if blocked == 0 else 2)


    @pytest.mark.parametrize("flag, against", [(True, Actor.RED), (False, None)])
    def test_only_a_buff_with_against_trigger_remembers_whom_it_blocks(self, load_champion, flag, against):
        # A damage block from an ordinary self-cast blocks everyone, pets too.
        champion = load_champion("darius")
        champion.passive.buffs.append(Buff(name="block", damage_block="30", against_trigger=flag))
        darius = character(champion)
        assert darius.apply_buff("block", darius, 1, 0, against=Actor.RED).against == against


    def test_it_never_heals_and_counts_as_mitigated(self, aatrox_with_items):
        aatrox_with_items.active_buffs["plating"] = BuffInstance(Buff(name="plating", damage_block="30"), aatrox_with_items,
                                                                 ActionType.PASSIVE, 1, 0, None)
        _, results = aatrox_with_items._apply_damages([true_damage(20)], 30)
        assert (results[0].value, results[0].mitigated) == (0, 20)
        assert "plating" not in aatrox_with_items.active_buffs


class TestInvulnerable():

    @pytest.mark.parametrize("status", [StatusType.INVULNERABLE, StatusType.STASIS])
    def test_every_damage_is_dropped(self, aatrox_with_items, status):
        aatrox_with_items.status_effects = defaultdict(list, {status: [(60, 0)]})
        hp = aatrox_with_items.current_hp
        assert aatrox_with_items._apply_damages([true_damage(50), true_damage(0, execute=True)], 30) == ([], [])
        assert aatrox_with_items.current_hp == hp


    def test_stasis_is_untargetable_too(self, aatrox_with_items):
        aatrox_with_items.status_effects = defaultdict(list, {StatusType.STASIS: [(60, 0)]})
        assert aatrox_with_items.is_untargetable(30)
        aatrox_with_items.status_effects = defaultdict(list, {StatusType.INVULNERABLE: [(60, 0)]})
        assert not aatrox_with_items.is_untargetable(30)


    def test_nothing_triggers_from_dropped_damage(self, load_champion):
        defender = load_champion("darius")
        defender.passive.rules.append(Rule(trigger=Trigger.ON_START, actions=[StatusAction(
            type_=RuleActionType.STATUS, props=StatusProps(target=Target.SELF, status=StatusType.INVULNERABLE, duration="10"))]))
        defender = character(bone_plating(defender))
        sim = Simulation(character(load_champion("veigar")), defender)

        sim.do_combo(combo(ActionType.Q))

        assert hits_on_red(sim, ActionType.Q) == []
        assert "plating" not in defender.active_buffs


def true_damage(value: float, execute: bool = False) -> QueueComponent:
    return QueueComponent(ActionType.Q, Actor.RED, Actor.BLUE, EffectType.DAMAGE, ProcessedDamageProperties(
        value=value, flat_pen=0, percent_pen=0, dmg_sub_type=DamageSubType.TRUE, execute=execute))
