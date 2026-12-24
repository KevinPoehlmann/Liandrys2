import pytest

from src.server.models.enums import (ActionType, Actor, DamageSubType, DamageType, EffectType, OriginKind, RuleActionType,
                                     Stat, Trigger, to_ticks)
from src.server.models.result import Origin
from src.server.models.request import Action, Rank
from src.server.models.rule import AttackDamage, Buff, DamageAction, DamageProps, Target
from src.server.simulation.character import Character
from src.server.simulation.simulation import Simulation
from src.tests.helpers import regenerated_health


# Expected values are calculated by hand from the fixtures (live wiki values).
# The Collector: 50 AD, 10 lethality (flat armor penetration), 25 % crit chance; crits deal 200 %.
GROWTH_LVL_6 = 3.95
COLLECTOR_AD, LETHALITY, CRIT_CHANCE = 50, 10, 0.25
EXPECTED_CRIT = 1 + CRIT_CHANCE * (2 - 1)
RIVEN_BASE_AD = 64 + 3 * GROWTH_LVL_6
RIVEN_AD = RIVEN_BASE_AD + COLLECTOR_AD
RIVEN_MAX_HP = 630 + 100 * GROWTH_LVL_6
RIVEN_ARMOR = 33 + 4.4 * GROWTH_LVL_6
DARIUS_AD = 64 + 5 * GROWTH_LVL_6 + COLLECTOR_AD
DARIUS_ARMOR = 37 + 5.2 * GROWTH_LVL_6
DARIUS_MAX_HP = 652 + 114 * GROWTH_LVL_6
VAYNE_AD = 60 + 2.35 * GROWTH_LVL_6 + COLLECTOR_AD
VAYNE_ARMOR = 23 + 4.6 * GROWTH_LVL_6
ANNIE_ARMOR = 23 + 4 * GROWTH_LVL_6
ANNIE_MAX_HP = 560 + 96 * GROWTH_LVL_6
THORNMAIL_ARMOR, THORNMAIL_HP = 75, 150
RIVEN_HIT_TICK = 8

DEATH = Origin(kind=OriginKind.ITEM, name="The Collector")


def physical(raw: float, armor: float) -> float:
    return raw * 100 / (100 + armor - LETHALITY)


def action(action_type: ActionType, crit: bool | None = None, actor: Actor = Actor.BLUE) -> Action:
    target = Actor.RED if actor == Actor.BLUE else Actor.BLUE
    return Action(actor=actor, target=target, action_type=action_type, crit=crit)


def damage(sim: Simulation, kind: OriginKind, name: str) -> list[tuple[int, float]]:
    return [
        (event.tick, result.value)
        for event in sim.effect_list
        for result in event.result
        if result.origin.kind == kind and result.origin.name == name and result.type_ == EffectType.DAMAGE
    ]


@pytest.fixture
def riven(load_champion, load_item) -> Character:
    return Character(load_champion("riven"), 6, Rank(q=3, w=1, e=1, r=1), [load_item("the_collector")])


@pytest.fixture
def darius(load_champion) -> Character:
    return Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), [])


class TestCriticalStrikes():

    @pytest.mark.parametrize("crit, factor", [(None, EXPECTED_CRIT), (True, 2), (False, 1)])
    def test_attack_crits_by_choice_or_expected_value(self, riven, darius, crit, factor):
        sim = Simulation(riven, darius)

        sim.do_combo([action(ActionType.BA, crit)])

        assert damage(sim, OriginKind.ATTACK, "BA") == [(RIVEN_HIT_TICK, pytest.approx(physical(factor * RIVEN_AD, DARIUS_ARMOR)))]


    @pytest.mark.parametrize("crit, factor", [(None, 1 + CRIT_CHANCE * (2.3 - 1)), (True, 2.3)])
    def test_bonus_crit_damage_adds_to_the_base(self, riven, darius, crit, factor):
        # Infinity Edge: +30 % crit damage.
        riven.items[0].stats[Stat.CRIT_DAMAGE] = 0.3
        sim = Simulation(riven, darius)

        sim.do_combo([action(ActionType.BA, crit)])

        assert damage(sim, OriginKind.ATTACK, "BA") == [(RIVEN_HIT_TICK, pytest.approx(physical(factor * RIVEN_AD, DARIUS_ARMOR)))]


    @pytest.mark.parametrize("crit", [None, True])
    def test_base_crit_damage_one_ignores_the_bonus(self, riven, darius, crit):
        # Ashe (base 1.0) with Infinity Edge, practice tool: 184 normal, 185 crit. Her passive still reads the bonus.
        riven.champion.crit_damage = 1.0
        riven.items[0].stats[Stat.CRIT_DAMAGE] = 0.3
        sim = Simulation(riven, darius)

        sim.do_combo([action(ActionType.BA, crit)])

        assert damage(sim, OriginKind.ATTACK, "BA") == [(RIVEN_HIT_TICK, pytest.approx(physical(RIVEN_AD, DARIUS_ARMOR)))]
        assert riven.get_stat(Stat.CRIT_DAMAGE) - riven.get_base_stat(Stat.CRIT_DAMAGE) == pytest.approx(0.3)


    def test_on_hit_damage_doesnt_crit(self, load_champion, load_item, darius):
        riven = Character(load_champion("riven"), 6, Rank(q=3, w=1, e=1, r=1), [load_item("the_collector"), load_item("sheen")])
        sim = Simulation(riven, darius)

        sim.do_combo([action(ActionType.Q), action(ActionType.BA, crit=True)])

        [(_, proc)] = damage(sim, OriginKind.ITEM, "Sheen")
        assert proc == pytest.approx(physical(RIVEN_BASE_AD, DARIUS_ARMOR))


    def test_crippling_strike_crits_with_the_attack(self, load_champion, load_item):
        darius = Character(load_champion("darius"), 6, Rank(q=0, w=1, e=0, r=0), [load_item("the_collector")])
        vayne = Character(load_champion("vayne"), 6, Rank(q=1, w=1, e=1, r=1), [])
        sim = Simulation(darius, vayne)

        sim.do_combo([action(ActionType.W), action(ActionType.BA, crit=True)])

        assert [value for _, value in damage(sim, OriginKind.ABILITY, "W")] == [pytest.approx(physical(2 * 0.4 * DARIUS_AD, VAYNE_ARMOR))]


    def test_tumble_doesnt_crit(self, load_champion, load_item, darius):
        vayne = Character(load_champion("vayne"), 6, Rank(q=3, w=0, e=0, r=0), [load_item("the_collector")])
        sim = Simulation(vayne, darius)

        sim.do_combo([action(ActionType.Q), action(ActionType.BA, crit=True)])

        assert [value for _, value in damage(sim, OriginKind.ABILITY, "Q")] == [pytest.approx(physical(0.95 * VAYNE_AD, DARIUS_ARMOR))]
        assert [value for _, value in damage(sim, OriginKind.ATTACK, "BA")] == [pytest.approx(physical(2 * VAYNE_AD, DARIUS_ARMOR))]


    @staticmethod
    def _riven_with_spellblade(load_champion, load_item, trigger: Trigger, amount: str) -> Character:
        sheen = load_item("sheen")
        rule = sheen.passives[0].buffs[0].rules[0]
        rule.trigger, rule.actions[0].props.amount = trigger, amount
        return Character(load_champion("riven"), 6, Rank(q=3, w=1, e=1, r=1), [load_item("the_collector"), sheen])


    @pytest.mark.parametrize("trigger", [Trigger.ON_HIT, Trigger.ON_ATTACK])
    @pytest.mark.parametrize("crit, factor", [(None, CRIT_CHANCE), (True, 1), (False, 0)])
    def test_attack_rules_read_the_crit_choice(self, load_champion, load_item, darius, trigger, crit, factor):
        # Garen Q's bonus crits by its own factor: `1 + crit * 0.29 / crit_damage` (docs/league-mechanics.md).
        riven = self._riven_with_spellblade(load_champion, load_item, trigger, "10 + 100 * crit")
        sim = Simulation(riven, darius)

        sim.do_combo([action(ActionType.Q), action(ActionType.BA, crit)])

        [(_, proc)] = damage(sim, OriginKind.ITEM, "Sheen")
        assert proc == pytest.approx(physical(10 + 100 * factor, DARIUS_ARMOR))


    def test_crit_is_zero_outside_attacks(self, load_champion, load_item, darius):
        riven = self._riven_with_spellblade(load_champion, load_item, Trigger.ON_HIT, "SpellbladeDamage")
        on_cast = riven.items[1].passives[0].rules[0]
        on_cast.actions.append(DamageAction(type_=RuleActionType.DAMAGE, props=DamageProps(
            target=Target.TARGET, amount="10 + 100 * crit", dmg_sub_type=DamageSubType.PHYSIC)))
        sim = Simulation(riven, darius)

        sim.do_combo([action(ActionType.Q), action(ActionType.BA, crit=True)])

        assert damage(sim, OriginKind.ITEM, "Sheen")[0][1] == pytest.approx(physical(10, DARIUS_ARMOR))


class TestDeath():

    ATTACK = physical(RIVEN_AD, DARIUS_ARMOR)

    def test_executes_below_5_percent(self, riven, darius):
        darius.current_hp = self.ATTACK + 0.04 * DARIUS_MAX_HP
        sim = Simulation(riven, darius)

        sim.do_combo([action(ActionType.BA, crit=False)])

        assert damage(sim, OriginKind.ITEM, "The Collector") == [(RIVEN_HIT_TICK, pytest.approx(0.04 * DARIUS_MAX_HP))]
        assert sim.deaths[Actor.RED] == RIVEN_HIT_TICK


    def test_no_execute_above_5_percent(self, riven, darius):
        darius.current_hp = self.ATTACK + 0.06 * DARIUS_MAX_HP
        sim = Simulation(riven, darius)

        sim.do_combo([action(ActionType.BA, crit=False)])

        assert damage(sim, OriginKind.ITEM, "The Collector") == []


    def test_damage_over_time_executes_too(self, load_champion, load_item):
        # E rank 0: its passive armor penetration would change the numbers.
        darius = Character(load_champion("darius"), 6, Rank(q=1, w=1, e=0, r=1), [load_item("the_collector")])
        riven = Character(load_champion("riven"), 6, Rank(q=1, w=1, e=1, r=1), [])
        # After the attack Riven is 1 health above 5 %; her regeneration until the first bleed tick (about 2 health)
        # is less than the bleed tick ((18 + 0.3 * 50) / 4 = 8.25 raw, about 5.9 after armor).
        riven.current_hp = physical(DARIUS_AD, RIVEN_ARMOR) + 0.05 * RIVEN_MAX_HP + 1
        sim = Simulation(darius, riven)

        sim.do_combo([action(ActionType.BA, crit=False)])

        bleed_ticks = [tick for tick, _ in damage(sim, OriginKind.PASSIVE, "passive")]
        [(execute_tick, _)] = damage(sim, OriginKind.ITEM, "The Collector")
        assert execute_tick == bleed_ticks[0]


    def test_damage_only_to_a_shield_doesnt_execute(self, load_champion, load_item):
        # Vayne's attack (119.3 AD into 103.8 armor = 58.5) stays below Molten Shield's 60; Annie is below 5 % already.
        vayne = Character(load_champion("vayne"), 6, Rank(q=0, w=0, e=0, r=0), [load_item("the_collector")])
        annie = Character(load_champion("annie"), 6, Rank(q=3, w=1, e=1, r=1), [load_item("thornmail")])
        annie.current_hp = 0.04 * (ANNIE_MAX_HP + THORNMAIL_HP)
        sim = Simulation(vayne, annie)

        sim.do_combo([Action(actor=Actor.RED, target=Actor.RED, action_type=ActionType.E), action(ActionType.BA, crit=False)])

        assert annie.damage_shielded == pytest.approx(physical(VAYNE_AD, ANNIE_ARMOR + THORNMAIL_ARMOR))
        assert damage(sim, OriginKind.ITEM, "The Collector") == []


    def test_two_executes_in_one_tick_take_the_health_once(self, load_champion, load_item, darius):
        # The attack and Mist's Edge each trigger The Collector in the same tick.
        riven = Character(load_champion("riven"), 6, Rank(q=3, w=1, e=1, r=1),
                          [load_item("the_collector"), load_item("blade_of_the_ruined_king")])
        darius.current_hp = 150
        sim = Simulation(riven, darius)

        sim.do_combo([action(ActionType.BA, crit=False)])

        assert len(damage(sim, OriginKind.ITEM, "The Collector")) == 2
        assert darius.current_hp == pytest.approx(0)


    def test_the_dead_dont_regenerate(self, riven, darius):
        darius.current_hp = self.ATTACK + 0.04 * DARIUS_MAX_HP
        sim = Simulation(riven, darius)

        sim.do_combo([action(ActionType.BA, crit=False), action(ActionType.BA, crit=False)])

        assert sim.deaths[Actor.RED] == RIVEN_HIT_TICK
        assert regenerated_health(sim, Actor.RED) == 0


class TestReplacedAttackDamage():
    """A buff that replaces the attack's damage (Sylas' Petricite Burst: magic, its own crit multiplier)."""

    @staticmethod
    def riven_with_burst(load_champion, load_item, crit_damage: str | None) -> Character:
        champion = load_champion("riven")
        champion.passive.values["BurstDamage"] = "1.3 * ad"
        champion.passive.buffs.append(Buff(name="burst", duration="4", attack_damage=AttackDamage(
            amount="BurstDamage", dmg_sub_type=DamageSubType.MAGIC, crit_damage=crit_damage)))
        return Character(champion, 6, Rank(q=3, w=1, e=1, r=1), [load_item("the_collector")])

    @staticmethod
    def magic(raw: float, target: Character) -> float:
        return raw * 100 / (100 + target.get_stat(Stat.MR))


    @pytest.mark.parametrize("crit_damage, factor", [(None, 2), ("1.5", 1.5)])
    def test_replaced_damage_reads_its_container_and_crits_by_its_multiplier(self, load_champion, load_item, darius,
                                                                              crit_damage, factor):
        riven = self.riven_with_burst(load_champion, load_item, crit_damage)
        riven.apply_buff("burst", riven, 1, 0)
        sim = Simulation(riven, darius)

        sim.do_combo([action(ActionType.BA, crit=True)])

        [result] = [result for event in sim.effect_list for result in event.result if result.type_ == EffectType.DAMAGE]
        assert result.value == pytest.approx(self.magic(factor * 1.3 * RIVEN_AD, darius))
        assert result.origin == Origin(kind=OriginKind.ATTACK, name="BA", buff="burst")


    def test_replaced_damage_carries_its_extra_tags(self, load_champion, load_item, darius):
        # Takedown's attack is basic and ability damage at once.
        riven = self.riven_with_burst(load_champion, load_item, None)
        riven.passive.buffs[-1].attack_damage.dmg_type = [DamageType.BASIC, DamageType.ABILITY]
        riven.apply_buff("burst", riven, 1, 0)
        sim = Simulation(riven, darius)

        sim.do_combo([action(ActionType.BA, crit=False)])

        [result] = [result for event in sim.effect_list for result in event.result if result.type_ == EffectType.DAMAGE]
        assert set(result.dmg_tags) == {DamageType.BASIC, DamageType.ABILITY}


    def test_replaced_damage_must_stay_basic(self):
        with pytest.raises(ValueError, match="must keep"):
            AttackDamage(amount="ad", dmg_type=[DamageType.ABILITY])


    def test_attack_without_the_buff_is_physical(self, load_champion, load_item, darius):
        riven = self.riven_with_burst(load_champion, load_item, "1.5")
        sim = Simulation(riven, darius)

        sim.do_combo([action(ActionType.BA, crit=True)])

        assert damage(sim, OriginKind.ATTACK, "BA") == [(RIVEN_HIT_TICK, pytest.approx(physical(2 * RIVEN_AD, DARIUS_ARMOR)))]
