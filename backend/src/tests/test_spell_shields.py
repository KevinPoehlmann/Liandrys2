import pytest

from src.server.models.champion import Champion
from src.server.models.enums import TICK_SECONDS, ActionType, Actor, EffectType, RuleActionType, Target, Trigger
from src.server.models.request import Action, Rank
from src.server.models.rule import ApplyBuffAction, ApplyBuffProps, Buff, DamageAction, HealAction, HealProps, Rule
from src.server.simulation.character import Character
from src.server.simulation.simulation import Simulation


def shielded(champion: Champion, heal_on_block: str | None = None) -> Champion:
    """The champion starts with a spell shield; with `heal_on_block` it heals when the shield blocks (like Sivir E)."""
    rules = [Rule(trigger=Trigger.ON_SPELL_SHIELD_BLOCK,
                  actions=[HealAction(type_=RuleActionType.HEAL, props=HealProps(target=Target.SELF, amount=heal_on_block))])
             ] if heal_on_block else []
    champion.passive.buffs.append(Buff(name="veil", spell_shield=True, rules=rules))
    champion.passive.rules.append(Rule(trigger=Trigger.ON_START, actions=[
        ApplyBuffAction(type_=RuleActionType.APPLY_BUFF, props=ApplyBuffProps(buff="veil", target=Target.SELF))]))
    return champion


def veigar(champion: Champion) -> Character:
    return Character(champion, 6, Rank(q=3, w=1, e=1, r=1), [])


def darius(champion: Champion) -> Character:
    return Character(champion, 6, Rank(q=1, w=1, e=1, r=1), [])


def blockable_q(champion: Champion) -> Champion:
    champion.q.blocked_by_spell_shield = True
    return champion


def q_hits(sim: Simulation) -> list[int]:
    return [event.tick for event in sim.effect_list for result in event.result
            if result.source == ActionType.Q and result.type_ == EffectType.DAMAGE and result.target == Actor.RED]


def cast(*slots: ActionType) -> list[Action]:
    return [Action(actor=Actor.BLUE, target=Actor.RED, action_type=slot) for slot in slots]


class TestSpellShield():

    def test_it_blocks_a_blockable_ability_and_breaks(self, load_champion):
        defender = darius(shielded(load_champion("darius")))
        sim = Simulation(veigar(blockable_q(load_champion("veigar"))), defender)

        sim.do_combo(cast(ActionType.Q))

        assert q_hits(sim) == []
        assert defender.get_buff_stacks("veil") == 0


    def test_an_ability_that_is_not_blockable_hits_and_keeps_the_shield(self, load_champion):
        defender = darius(shielded(load_champion("darius")))
        sim = Simulation(veigar(load_champion("veigar")), defender)

        sim.do_combo(cast(ActionType.Q))

        assert len(q_hits(sim)) == 1
        assert defender.get_buff_stacks("veil") == 1


    def test_the_owners_own_part_of_a_blocked_rule_still_happens(self, load_champion):
        # Veigar's Q rule also gives him Phenomenal Evil stacks, like Yasuo's Q stacks on a spell shield.
        attacker = veigar(blockable_q(load_champion("veigar")))
        sim = Simulation(attacker, darius(shielded(load_champion("darius"))))

        sim.do_combo(cast(ActionType.Q))

        assert attacker.get_buff_stacks("phenomenal_evil") > 0


    @pytest.mark.parametrize("delay, hits", [("0.066", 0), ("0.2", 1)])
    def test_it_blocks_every_instance_of_the_cast_within_a_tenth_of_a_second(self, load_champion, delay, hits):
        champion = blockable_q(load_champion("veigar"))
        rule = champion.q.stages[0].rules[0]
        champion.q.stages[0].rules.append(rule.copy(update={"delay": delay}))
        sim = Simulation(veigar(champion), darius(shielded(load_champion("darius"))))

        sim.do_combo(cast(ActionType.Q))

        assert len(q_hits(sim)) == hits


    def test_a_rule_can_override_its_container(self, load_champion):
        champion = blockable_q(load_champion("veigar"))
        champion.q.stages[0].rules[0].blocked_by_spell_shield = False
        sim = Simulation(veigar(champion), darius(shielded(load_champion("darius"))))

        sim.do_combo(cast(ActionType.Q))

        assert len(q_hits(sim)) == 1


    def test_the_bearer_reacts_to_the_block(self, load_champion):
        sim = Simulation(veigar(blockable_q(load_champion("veigar"))), darius(shielded(load_champion("darius"), "50")))

        sim.do_combo(cast(ActionType.Q))

        heals = [result for event in sim.effect_list for result in event.result
                 if result.type_ == EffectType.HEAL and result.target == Actor.RED]
        assert sum(result.value + result.overheal for result in heals) == pytest.approx(50)


    def test_a_shields_own_rules_react_only_to_its_own_block(self, load_champion):
        # Banshee's Veil next to Sivir E: the shield ending first breaks, only its rules run; a passive rule sees any block.
        champion = shielded(load_champion("darius"), "50")
        heal = lambda amount: HealAction(type_=RuleActionType.HEAL, props=HealProps(target=Target.SELF, amount=amount))
        champion.passive.buffs.append(Buff(name="short_veil", duration="5", spell_shield=True, rules=[
            Rule(trigger=Trigger.ON_SPELL_SHIELD_BLOCK, actions=[heal("20")])]))
        champion.passive.rules += [
            Rule(trigger=Trigger.ON_START, actions=[
                ApplyBuffAction(type_=RuleActionType.APPLY_BUFF, props=ApplyBuffProps(buff="short_veil", target=Target.SELF))]),
            Rule(trigger=Trigger.ON_SPELL_SHIELD_BLOCK, actions=[heal("5")])]
        defender = darius(champion)
        sim = Simulation(veigar(blockable_q(load_champion("veigar"))), defender)

        sim.do_combo(cast(ActionType.Q))

        heals = [result for event in sim.effect_list for result in event.result
                 if result.type_ == EffectType.HEAL and result.target == Actor.RED]
        assert sum(result.value + result.overheal for result in heals) == pytest.approx(25)
        assert defender.get_buff_stacks("veil") == 1


    def test_dot_ticks_are_never_blocked(self, load_champion):
        # The wiki's "persistent damage": the bleed's application can be blocked, its ticks can't.
        champion = load_champion("darius")
        champion.passive.blocked_by_spell_shield = True
        attacker = darius(champion)
        buff_rules = [rule for buff in champion.passive.buffs for rule in buff.rules]

        assert all(attacker.is_blocked_by_spell_shield(rule) for rule in champion.passive.rules
                   if rule.trigger != Trigger.ON_INTERVAL)
        assert not any(attacker.is_blocked_by_spell_shield(rule) for rule in buff_rules if rule.trigger == Trigger.ON_INTERVAL)
        assert any(rule.trigger == Trigger.ON_INTERVAL for rule in buff_rules)


    @pytest.mark.parametrize("cancelled, hits", [(False, 1), (True, 0)])
    def test_a_follow_up_can_be_cancelled_by_the_block(self, load_champion, cancelled, hits):
        # Sylas E2: a blocked chain means no pull and no knock-up, although they land after the 0.1 s window.
        champion = blockable_q(load_champion("veigar"))
        rule = champion.q.stages[0].rules[0]
        champion.q.stages[0].rules.append(rule.copy(update={"delay": "0.5", "cancelled_by_block": cancelled}))
        sim = Simulation(veigar(champion), darius(shielded(load_champion("darius"))))

        sim.do_combo(cast(ActionType.Q))

        assert len(q_hits(sim)) == hits


    def test_a_cancelled_follow_up_drops_the_owners_part_too(self, load_champion):
        # Sylas doesn't dash to a target whose spell shield blocked the chain; here Veigar's stacks stand for the dash.
        champion = blockable_q(load_champion("veigar"))
        first = champion.q.stages[0].rules[0]
        hit = [action for action in first.actions if isinstance(action, DamageAction)]
        champion.q.stages[0].rules = [first.copy(update={"actions": hit}),
                                      first.copy(update={"delay": "0.5", "cancelled_by_block": True})]
        attacker = veigar(champion)
        sim = Simulation(attacker, darius(shielded(load_champion("darius"))))

        sim.do_combo(cast(ActionType.Q))

        assert attacker.get_buff_stacks("phenomenal_evil") == 0


def passive_hits(sim: Simulation) -> list[int]:
    return [event.tick for event in sim.effect_list for result in event.result
            if result.source == ActionType.PASSIVE and result.type_ == EffectType.DAMAGE and result.target == Actor.RED]


def blockable_passive(champion: Champion, rule: dict) -> Champion:
    champion.passive.blocked_by_spell_shield = True
    champion.passive.rules.append(Rule.parse_obj(rule))
    return champion


def true_damage(amount: str) -> dict:
    return {"type_": "Damage", "props": {"target": "target", "amount": amount, "dmg_sub_type": "True"}}


class TestWhatOneShieldBlocks():

    def test_an_attack_is_blocked_when_its_hit_lands(self, load_champion):
        # The shield comes during the windup: the hit is still blocked, the windup's start didn't look for a shield.
        attack = {"type_": "Attack", "props": {"target": "target", "amount": "100"}}
        attacker = blockable_passive(load_champion("veigar"), {"trigger": "on_start", "actions": [attack]})
        defender = shielded(load_champion("darius"))
        defender.passive.rules[-1] = defender.passive.rules[-1].copy(update={"delay": "0.1"})
        sim = Simulation(veigar(attacker), darius(defender))

        sim.do_combo([])

        assert passive_hits(sim) == []
        assert sim.actors[Actor.RED].get_buff_stacks("veil") == 0


    def test_a_rule_without_a_cast_instance_is_blocked_as_a_whole(self, load_champion):
        rule = {"trigger": "on_start", "delay": "0.1", "actions": [true_damage("10"), true_damage("20")]}
        defender = darius(shielded(load_champion("darius")))
        sim = Simulation(veigar(blockable_passive(load_champion("veigar"), rule)), defender)

        sim.do_combo([])

        assert passive_hits(sim) == []


    def test_the_block_window_belongs_to_one_slot_of_the_cast(self, load_champion):
        # An item's on-cast rule pops the shield a tick before Q lands: Q, the same cast instance, still hits.
        plain = Simulation(veigar(blockable_q(load_champion("veigar"))), darius(load_champion("darius")))
        plain.do_combo(cast(ActionType.Q))
        q_lands = q_hits(plain)[0]
        on_cast = {"trigger": "on_cast", "delay": str((q_lands - 1) * TICK_SECONDS), "actions": [true_damage("10")]}
        attacker = blockable_passive(blockable_q(load_champion("veigar")), on_cast)
        sim = Simulation(veigar(attacker), darius(shielded(load_champion("darius"))))

        sim.do_combo(cast(ActionType.Q))

        assert (passive_hits(sim), q_hits(sim)) == ([], [q_lands])
