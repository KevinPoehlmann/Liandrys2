import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from src.server.models.champion import Champion
from src.server.models.enums import ActionType, Actor, EffectType, RuleActionType, Stat, Target, to_ticks
from src.server.models.pet import Pet, PetRecord
from src.server.models.request import Action, Rank
from src.server.models.rule import Rule
from src.server.routes.helpers import reject_reserved_inputs
from src.server.simulation.character import REGEN_TICKS, Character
from src.server.simulation.exceptions import DataError
from src.server.simulation.formula import evaluate_formula
from src.server.simulation.pet import PetCharacter
from src.server.simulation.simulation import MAX_SECONDS_AFTER_LAST_ACTION, Simulation


# Expected values are calculated by hand from the patch 16.23.1 fixtures (see test_group_annie.py).
GROWTH_LVL_6 = 3.95
ANNIE_MAX_HP = 560 + 96 * GROWTH_LVL_6
DARIUS_MR = 32 + 2.05 * GROWTH_LVL_6
R_RANK_1_MAGIC_PEN = 0.1

SUMMON_TICK = to_ticks(0.25)  # end of Annie's R cast
LIFETIME = to_ticks(2)
DUMMY = Actor("blue.dummy")


def dummy_pet(**passive) -> dict:
    return {
        "name": "dummy",
        "duration": "2",
        "stats": {"hp": "1000", "attackspeed": "1"},
        "attack": {"amount": "by_rank(10, 20, 30) + 0.01 * owner_max_hp", "dmg_type": ["Ability damage"],
                   "dmg_sub_type": "Magic", "windup": 0.2},
        "passive": {"name": "Dummy"} | passive,
    }


def rule(trigger: str | None, *actions: dict) -> dict:
    return {"trigger": trigger, "actions": list(actions)}


def action(type_: str, **props) -> dict:
    return {"type_": type_, "props": props}


def without_tibbers(champion: Champion) -> Champion:
    champion.r.pets = []
    for ability in (champion.q, champion.w, champion.e, champion.r):
        for stage in ability.stages:
            for stage_rule in stage.rules:
                stage_rule.actions = [
                    a for a in stage_rule.actions
                    if a.type_ != RuleActionType.SUMMON and getattr(a.props, "target", None) != Target.PET
                ]
    return champion


@pytest.fixture
def annie_with_pet(load_champion):
    def _build(pet: dict | None = None, e_rules: tuple[dict, ...] = (), scenario: dict | None = None,
               records: dict[str, PetRecord] | None = None) -> Character:
        champion = without_tibbers(load_champion("annie"))
        champion.pet_records = records or {}
        champion.r.pets.append(Pet.parse_obj(pet or dummy_pet()))
        champion.r.stages[0].rules.append(Rule.parse_obj(rule(None, action("Summon", pet="dummy"))))
        champion.e.stages[0].rules.extend(Rule.parse_obj(r) for r in e_rules)
        return Character(champion, 6, Rank(q=1, w=1, e=1, r=1), [], scenario=scenario)
    return _build


@pytest.fixture
def darius(load_champion) -> Character:
    return Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), [])


def combo(*action_types: ActionType) -> list[Action]:
    return [Action(actor=Actor.BLUE, target=Actor.RED, action_type=a) for a in action_types]


def pet_hits(sim: Simulation) -> list[tuple[int, float]]:
    return [
        (event.tick, result.value)
        for event in sim.effect_list
        for result in event.result
        if result.actor == DUMMY and result.type_ == EffectType.DAMAGE
    ]


class TestActorIds():

    @pytest.mark.parametrize("actor_id", ["blue", "red", "blue.tibbers", "red.ghoul#2", "blue.top.tibbers"])
    def test_valid_ids(self, actor_id):
        assert Action(actor=actor_id, target="red", action_type=ActionType.BA).actor == actor_id


    @pytest.mark.parametrize("actor_id", ["green", "Blue", "blue.", "blue.Tibbers", "blue#2"])
    def test_invalid_ids(self, actor_id):
        with pytest.raises(ValidationError):
            Action(actor=actor_id, target="red", action_type=ActionType.BA)


    def test_team_is_the_first_part(self):
        assert Actor("red.ghoul#2").team == Actor.RED


class TestPetModel():

    def test_name_must_fit_into_an_actor_id(self):
        with pytest.raises(ValidationError):
            Pet.parse_obj(dummy_pet() | {"name": "Tibbers"})


    @pytest.mark.parametrize("windup", [0, 1])
    def test_windup_is_a_share_of_the_attack_time(self, windup):
        pet = dummy_pet()
        pet["attack"]["windup"] = windup
        with pytest.raises(ValidationError):
            Pet.parse_obj(pet)


class TestSummon():

    def test_pet_attacks_on_its_own_until_it_expires(self, annie_with_pet, darius):
        sim = Simulation(annie_with_pet(), darius)

        sim.do_combo(combo(ActionType.R))

        # Attack time 1 s = 31 ticks, windup 20 % = 7 ticks; a third attack would start after the 2 s lifetime.
        raw = 10 + 0.01 * ANNIE_MAX_HP
        expected = pytest.approx(raw * 100 / (100 + DARIUS_MR * (1 - R_RANK_1_MAGIC_PEN)))
        assert pet_hits(sim) == [(SUMMON_TICK + 7, expected), (SUMMON_TICK + 31 + 7, expected)]
        assert sim.actors[DUMMY].expired


    @pytest.mark.parametrize("windup_max, windup_ticks", [(0.099, 3), (0.5, 7)])
    def test_windup_stops_growing_at_its_max(self, annie_with_pet, darius, windup_max, windup_ticks):
        # Tibbers: 40 % of the attack time while enraged, but 0.4 s instead of 0.64 at his base 0.625 attack speed.
        pet = dummy_pet()
        pet["attack"] |= {"windup_max": windup_max}
        sim = Simulation(annie_with_pet(pet), darius)

        sim.do_combo(combo(ActionType.R))

        assert [tick for tick, _ in pet_hits(sim)] == [SUMMON_TICK + windup_ticks, SUMMON_TICK + 31 + windup_ticks]

    def test_first_attack_waits_for_its_delay(self, annie_with_pet, darius):
        pet = dummy_pet()
        pet["attack"] |= {"first_attack_delay": "0.5"}
        sim = Simulation(annie_with_pet(pet), darius)

        sim.do_combo(combo(ActionType.R))

        start = SUMMON_TICK + to_ticks(0.5)
        assert [tick for tick, _ in pet_hits(sim)] == [start + 7, start + 31 + 7]


    def test_pet_crits_with_the_owners_crit_chance(self, load_champion, load_item):
        # The Collector gives Annie 25 % crit chance; only a pet whose attack can crit uses it (Aphelios' Sentry).
        def first_hit(can_crit: bool) -> float:
            pet = dummy_pet()
            pet["attack"] |= {"can_crit": can_crit}
            champion = without_tibbers(load_champion("annie"))
            champion.r.pets.append(Pet.parse_obj(pet))
            champion.r.stages[0].rules.append(Rule.parse_obj(rule(None, action("Summon", pet="dummy"))))
            annie = Character(champion, 6, Rank(q=1, w=1, e=1, r=1), [load_item("the_collector")])
            sim = Simulation(annie, Character(load_champion("darius"), 6, Rank(q=1, w=1, e=1, r=1), []))
            sim.do_combo(combo(ActionType.R))
            return pet_hits(sim)[0][1]

        assert first_hit(True) == pytest.approx(first_hit(False) * (1 + 0.25 * (2 - 1)))


    def test_attack_in_flight_misses_when_the_pet_expires(self, annie_with_pet, darius):
        # Lifetime 1.1 s = 34 ticks: the second attack starts at 31 but would only hit at 38.
        sim = Simulation(annie_with_pet(dummy_pet() | {"duration": "1.1"}), darius)

        sim.do_combo(combo(ActionType.R))

        assert [tick for tick, _ in pet_hits(sim)] == [SUMMON_TICK + 7]


    def test_endless_pet_attacks_until_the_simulation_ends(self, annie_with_pet, darius):
        sim = Simulation(annie_with_pet(dummy_pet() | {"duration": "inf"}), darius)

        sim.do_combo(combo(ActionType.R))

        # One attack every 31 ticks up to the cap, 60 s after R.
        assert len(pet_hits(sim)) == (to_ticks(MAX_SECONDS_AFTER_LAST_ACTION) - SUMMON_TICK - 7) // 31 + 1
        assert not sim.actors[DUMMY].expired


    def test_pet_lasting_0_seconds_runs_its_start_rules_but_never_attacks(self, annie_with_pet, darius):
        aura = rule("on_start", action("Damage", target="target", amount="5", dmg_sub_type="True"))
        sim = Simulation(annie_with_pet(dummy_pet(rules=[aura]) | {"duration": "0"}), darius)

        sim.do_combo(combo(ActionType.R))

        assert [tick for tick, _ in pet_hits(sim)] == [SUMMON_TICK]
        assert sim.actors[DUMMY].expired


    def test_pet_buff_from_its_passive_changes_its_attacks(self, annie_with_pet, darius):
        frenzy = {"name": "frenzy", "duration": "1", "stats": [{"stat": "attackspeed", "formula": "1"}]}
        pet = dummy_pet(rules=[rule("on_start", action("ApplyBuff", buff="frenzy", target="self"))], buffs=[frenzy])
        sim = Simulation(annie_with_pet(pet), darius)

        sim.do_combo(combo(ActionType.R))

        # Frenzy (1 s = 31 ticks) doubles the attack speed: attack time 16 ticks, windup 4 ticks. It ends during the
        # second attack's timer, which stretches to a full slow attack (31 ticks); the third attack is slow too.
        assert [tick for tick, _ in pet_hits(sim)] == [SUMMON_TICK + 4, SUMMON_TICK + 16 + 4, SUMMON_TICK + 16 + 31 + 7]


    def test_pet_can_make_an_attack(self, annie_with_pet, darius):
        # An Attack action at the summon: attack speed 2 gives a 0.1 s windup, the pet's missile speed 0 no flight.
        strike = action("Attack", target="target", amount="50", attack_speed="2")
        sim = Simulation(annie_with_pet(dummy_pet(rules=[rule("on_start", strike)])), darius)

        sim.do_combo(combo(ActionType.R))

        assert [tick for tick, _ in pet_hits(sim)] == [SUMMON_TICK + to_ticks(0.1), SUMMON_TICK + 7, SUMMON_TICK + 31 + 7]


    def test_owner_can_target_its_pet(self, annie_with_pet, darius):
        shield_pet = rule(None, action("Shield", target="pet", amount="50", duration="3"))
        sim = Simulation(annie_with_pet(e_rules=(shield_pet,)), darius)

        sim.do_combo(combo(ActionType.R, ActionType.E))

        assert [shield.value for shield in sim.actors[DUMMY].shields] == [50]


    def test_rule_for_the_pet_does_nothing_without_a_pet(self, annie_with_pet, darius):
        shield_pet = rule(None, action("Shield", target="pet", amount="50", duration="3"))
        sim = Simulation(annie_with_pet(e_rules=(shield_pet,)), darius)

        sim.do_combo(combo(ActionType.E))

        assert DUMMY not in sim.actors


    def test_pet_can_target_its_owner(self, annie_with_pet, darius):
        pet = dummy_pet(rules=[rule("on_start", action("Shield", target="owner", amount="30", duration="3"))])
        annie = annie_with_pet(pet)
        sim = Simulation(annie, darius)

        sim.do_combo(combo(ActionType.R))

        assert [(shield.value, shield.actor) for shield in annie.shields] == [(30, DUMMY)]


    def test_owner_knows_the_buffs_of_its_pets(self, annie_with_pet):
        frenzy = {"name": "frenzy", "duration": "1"}
        annie = annie_with_pet(dummy_pet(buffs=[frenzy]))

        assert annie.buff_definitions["frenzy"][1] == ActionType.R


    def test_expiry_ends_the_buffs_the_pet_put_on_others(self, annie_with_pet, darius):
        mark = {"name": "dummy_mark"}  # no duration: only the expiry can end it
        pet = dummy_pet(rules=[rule("on_start", action("ApplyBuff", buff="dummy_mark", target="target"))], buffs=[mark])
        sim = Simulation(annie_with_pet(pet), darius)

        sim.do_combo(combo(ActionType.R))

        assert darius.get_buff_stacks("dummy_mark") == 0


    def test_several_pets_get_numbers(self, annie_with_pet, darius):
        sim = Simulation(annie_with_pet(), darius)

        sim._summon("dummy", Actor.BLUE, 0)
        sim._summon("dummy", Actor.BLUE, 0)

        assert [actor for actor in sim.actors if isinstance(sim.actors[actor], PetCharacter)] == ["blue.dummy", "blue.dummy#2"]


    def test_pet_regeneration_starts_at_its_summon(self, annie_with_pet, darius):
        # A late pet used to make up every regeneration interval since the fight started, all at once.
        stats = {"hp": "1000", "attackspeed": "1", "hp_regen": "50"}
        sim = Simulation(annie_with_pet(dummy_pet() | {"stats": stats}), darius)
        summon = 10 * REGEN_TICKS
        sim._summon("dummy", Actor.BLUE, summon)
        pet = sim.actors[DUMMY]
        pet.current_hp -= 500

        assert pet.regenerate(summon + REGEN_TICKS - 1, DUMMY) == []
        assert [tick for tick, _ in pet.regenerate(summon + REGEN_TICKS, DUMMY)] == [summon + REGEN_TICKS]


class TestPetContext():
    """A pet's formulas, buffs and inputs run as the pet, with its owner's ranks and scenario."""

    FRENZY = {"name": "frenzy", "stats": [{"stat": "attackspeed", "formula": f"owner_max_hp / {ANNIE_MAX_HP}"}]}

    def test_pet_buff_applied_by_the_owner_runs_as_the_pet(self, annie_with_pet, darius):
        # `owner_max_hp` exists only in the pet's context; as Annie's buff the formula would fail.
        endless = dummy_pet(buffs=[self.FRENZY]) | {"duration": "inf"}
        enrage = rule(None, action("ApplyBuff", buff="frenzy", target="pet"))
        sim = Simulation(annie_with_pet(endless, e_rules=(enrage,)), darius)

        sim.do_combo(combo(ActionType.R, ActionType.E))

        pet = sim.actors[DUMMY]
        assert pet.active_buffs["frenzy"].source is pet
        assert pet.get_stat(Stat.ATTACKSPEED_P) == pytest.approx(2)

    FURY = {"name": "fury", "duration": "inf", "rules": [rule("on_stack", action("ResetAttack"))]}

    def test_attack_reset_makes_the_pet_attack_at_once(self, annie_with_pet, darius):
        # Tibbers' enrage from Annie's stun: he attacks at once instead of after his running 1 s timer.
        fury = rule(None, action("ApplyBuff", buff="fury", target="pet"))
        sim = Simulation(annie_with_pet(dummy_pet(buffs=[self.FURY]), e_rules=(fury,)), darius)
        e_after_r = Action(actor=Actor.BLUE, target=Actor.RED, action_type=ActionType.E, delay=0.5)

        sim.do_combo(combo(ActionType.R) + [e_after_r])

        reset = SUMMON_TICK + to_ticks(0.5)
        assert [tick for tick, _ in pet_hits(sim)] == [SUMMON_TICK + 7, reset + 7, reset + 31 + 7]

    @pytest.mark.parametrize("delay", ["0", "0.5"])
    def test_attack_reset_on_the_summon_keeps_the_first_attack(self, annie_with_pet, darius, delay):
        # Tibbers' enrage on the summon: no timer runs yet, so his first attack keeps its delay and comes once.
        pet = dummy_pet(buffs=[self.FURY], rules=[rule("on_start", action("ApplyBuff", buff="fury", target="self"))])
        pet["attack"] |= {"first_attack_delay": delay}
        sim = Simulation(annie_with_pet(pet), darius)

        sim.do_combo(combo(ActionType.R))

        start = SUMMON_TICK + to_ticks(float(delay))
        assert [tick for tick, _ in pet_hits(sim)] == [start + 7, start + 31 + 7]

    def test_pet_buff_does_nothing_without_a_pet(self, annie_with_pet, darius):
        mark = rule(None, action("ApplyBuff", buff="frenzy", target="target"))
        sim = Simulation(annie_with_pet(dummy_pet(buffs=[self.FRENZY]), e_rules=(mark,)), darius)

        sim.do_combo(combo(ActionType.E))

        assert darius.get_buff_stacks("frenzy") == 0

    def test_a_snapshot_owner_keeps_its_health_live(self, annie_with_pet):
        # Only stats and level are frozen at the summon; health is the owner's state.
        annie = annie_with_pet(dummy_pet() | {"snapshot_owner": True})
        annie._remember_hp(0)
        annie.current_hp -= 100
        definition, slot = annie.pet_definitions["dummy"]
        context = PetCharacter(definition, annie, slot).formula_context(ActionType.PASSIVE)
        annie.current_hp -= 50

        assert evaluate_formula("owner_missing_hp", context) == pytest.approx(150)
        assert evaluate_formula("owner_hp_before_hit", context) == pytest.approx(ANNIE_MAX_HP)

    def test_adaptive_force_on_a_pet_follows_the_owners_type(self, annie_with_pet):
        # The pet's bonus AD and AP tie at 0, and it has no champion record to break the tie. Annie is magic.
        annie = annie_with_pet(dummy_pet(stats=[{"stat": "adaptive force", "formula": "10"}]))
        definition, slot = annie.pet_definitions["dummy"]
        pet = PetCharacter(definition, annie, slot)

        assert pet.get_stat(Stat.AP) == pytest.approx(10)
        assert pet.get_stat(Stat.AD) == pytest.approx(pet.get_base_stat(Stat.AD))

    def test_pet_formulas_read_the_owners_ranks_and_cooldowns(self, annie_with_pet):
        annie = annie_with_pet(dummy_pet() | {"stats": {"hp": "1000 * rank_r", "armor": "cooldown", "attackspeed": "1"}})
        definition, slot = annie.pet_definitions["dummy"]
        pet = PetCharacter(definition, annie, slot)

        assert pet.get_base_stat(Stat.HP) == 1000
        assert pet.get_base_stat(Stat.ARMOR) == pytest.approx(annie.get_cooldown(ActionType.R))

    def test_pet_inputs_are_set_through_the_owner(self, annie_with_pet):
        pet = dummy_pet(inputs=[{"name": "allies_near"}]) | {"stats": {"hp": "1000 + 100 * allies_near", "attackspeed": "1"}}
        annie = annie_with_pet(pet, scenario={"allies_near": 2})
        definition, slot = annie.pet_definitions["dummy"]

        assert PetCharacter(definition, annie, slot).get_base_stat(Stat.HP) == 1200

    def test_pet_rule_for_each_reads_the_owners_scenario(self, annie_with_pet, darius):
        shields = {"trigger": "on_start", "for_each": "charges",
                   "actions": [action("Shield", target="owner", amount="each", duration="3")]}
        annie = annie_with_pet(dummy_pet(inputs=[{"name": "charges", "many": True, "default": []}], rules=[shields]),
                               scenario={"charges": [10, 20]})
        sim = Simulation(annie, darius)

        sim.do_combo(combo(ActionType.R))

        assert sorted(shield.value for shield in annie.shields) == [10, 20]

    def test_pet_input_hiding_a_formula_variable_is_rejected_on_save(self, load_champion):
        champion = without_tibbers(load_champion("annie"))
        champion.r.pets.append(Pet.parse_obj(dummy_pet(inputs=[{"name": "bonus_ad"}])))

        with pytest.raises(HTTPException) as error:
            reject_reserved_inputs(champion)

        assert "bonus_ad" in error.value.detail

    def test_pet_without_attack_speed_is_a_data_error(self, annie_with_pet, darius):
        sim = Simulation(annie_with_pet(dummy_pet() | {"stats": {"hp": "1000"}}), darius)

        with pytest.raises(DataError, match="attackspeed"):
            sim.do_combo(combo(ActionType.R))


# Tibbers' CommunityDragon record (annietibbers.bin.json).
TIBBERS_RECORD = PetRecord(hp=850, hp_per_lvl=150, ad=0, ad_per_lvl=0, armor=0, armor_per_lvl=0, mr=0, mr_per_lvl=0,
                           movementspeed=350, attackrange=150, attackspeed=1.736, attack_windup=0.4, missile_speed=0)


class TestPetRecord():

    @staticmethod
    def record_pet(annie_with_pet, record: PetRecord = TIBBERS_RECORD, **attack) -> PetCharacter:
        pet = dummy_pet() | {"character": "annietibbers", "stats": {"attackspeed": "1"}}
        pet["attack"] = {"amount": "10"} | attack
        annie = annie_with_pet(pet, records={"annietibbers": record})
        definition, slot = annie.pet_definitions["dummy"]
        return PetCharacter(definition, annie, slot)

    def test_stats_without_a_formula_come_from_the_record(self, annie_with_pet):
        pet = self.record_pet(annie_with_pet)

        assert pet.get_base_stat(Stat.HP) == 850 + 150 * 5  # linear in the owner's level (6)
        assert pet.get_base_stat(Stat.MOVESPEED) == 350
        assert pet.get_base_stat(Stat.ATTACKSPEED_P) == 1  # the formula wins over the record's 1.736

    def test_windup_and_missile_speed_come_from_the_record(self, annie_with_pet):
        melee = self.record_pet(annie_with_pet)
        ranged = self.record_pet(annie_with_pet, TIBBERS_RECORD.copy(update={"missile_speed": 1200}))

        assert melee.windup_time(1.0) == pytest.approx(0.4)
        assert (melee.is_ranged, ranged.is_ranged) == (False, True)
        assert ranged.attack_missile_speed() == 1200

    def test_the_entered_attack_wins_over_the_record(self, annie_with_pet):
        pet = self.record_pet(annie_with_pet, windup=0.25, missile_speed=900)

        assert pet.windup_time(1.0) == pytest.approx(0.25)
        assert pet.attack_missile_speed() == 900

    def test_pet_without_windup_or_record_is_a_data_error(self, annie_with_pet, darius):
        pet = dummy_pet() | {"character": "annietibbers"}
        pet["attack"] = {"amount": "10"}
        sim = Simulation(annie_with_pet(pet), darius)

        with pytest.raises(DataError, match="windup"):
            sim.do_combo(combo(ActionType.R))

    def test_character_must_be_a_cdragon_folder_name(self):
        with pytest.raises(ValidationError, match="folder name"):
            Pet.parse_obj(dummy_pet() | {"character": "AnnieTibbers"})
