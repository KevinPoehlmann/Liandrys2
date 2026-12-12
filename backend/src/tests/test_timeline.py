"""What the response gives the timeline (when each action ran, statuses, buffs) and the setup panel (stats, inputs)."""
import json

from src.server.models.champion import Champion
from src.server.models.enums import ActionType, Actor, CostResource, EffectType, StatusType, stat_growth, to_ticks
from src.server.models.request import Action, Rank
from src.server.models.summonerspell import Summonerspell
from src.server.simulation.character import Character
from src.server.simulation.simulation import Simulation
from src.tests.test_interrupts import with_cc_at
from src.tests.test_lanes import blue, red, windup_ticks

RANK = Rank(q=1, w=1, e=1, r=1)
STUN_START, STUN_SECONDS = 0.1, 1


def character(model: Champion, **kwargs) -> Character:
    return Character(model, 6, RANK, [], **kwargs)


def cleanse() -> Summonerspell:
    with open("src/tests/static/test_group/summonerspells/cleanse.json", encoding="utf-8") as f:
        return Summonerspell.parse_obj(json.load(f))


class TestActions:

    def test_an_action_links_to_its_hits_by_the_cast(self, load_champion):
        response = Simulation(character(load_champion("annie")), character(load_champion("vayne"))).do_combo(
            [blue(ActionType.Q)])

        [q] = response.actions
        assert (q.index, q.actor, q.action_type, q.start, q.end) == (0, Actor.BLUE, ActionType.Q, 0, to_ticks(0.25))
        hit_casts = {result.cast for event in response.effect_list for result in event.result
                     if result.type_ == EffectType.DAMAGE and result.source == ActionType.Q}
        assert hit_casts == {q.cast}

    def test_waiting_for_the_cooldown_shows_between_earliest_and_start(self, load_champion):
        annie = character(load_champion("annie"))
        response = Simulation(annie, character(load_champion("vayne"))).do_combo([blue(ActionType.Q), blue(ActionType.Q)])

        first, second = response.actions
        assert second.earliest == first.end
        assert second.start == first.cooldown_ready > second.earliest
        assert second.cooldown_ready == annie.cooldowns[ActionType.Q]  # the last one: as it stands at the fight's end

    def test_the_earliest_start_counts_the_delay(self, load_champion):
        response = Simulation(character(load_champion("annie")), character(load_champion("vayne"))).do_combo(
            [blue(ActionType.W), blue(ActionType.Q, delay=1)])

        assert response.actions[1].earliest == response.actions[0].end + to_ticks(1)

    def test_a_cancelled_attack_is_marked_and_starts_over_as_its_own_entry(self, load_champion):
        darius = character(load_champion("darius"))
        vayne = character(with_cc_at(load_champion("vayne"), STUN_START, StatusType.STUN, STUN_SECONDS))

        response = Simulation(vayne, darius).do_combo([red(ActionType.BA)])

        cancelled, restarted = response.actions
        assert (cancelled.index, cancelled.end, cancelled.interrupted) == (0, to_ticks(STUN_START), True)
        assert (restarted.index, restarted.interrupted) == (0, False)
        assert restarted.start == to_ticks(STUN_START) + to_ticks(STUN_SECONDS)
        assert restarted.end == restarted.start + windup_ticks(darius)

    def test_a_broken_channel_ends_at_the_break(self, load_champion):
        darius = character(with_cc_at(load_champion("darius"), 0.4, StatusType.STUN))

        response = Simulation(character(load_champion("vladimir")), darius).do_combo([blue(ActionType.E)])

        [e] = response.actions
        assert (e.channel_end, e.interrupted) == (to_ticks(0.4), True)


class TestStatuses:

    def test_a_stun_shows_with_its_source_and_duration(self, load_champion):
        vayne = character(with_cc_at(load_champion("vayne"), STUN_START, StatusType.STUN, STUN_SECONDS))

        response = Simulation(vayne, character(load_champion("darius"))).do_combo([])

        [stun] = response.statuses
        assert (stun.bearer, stun.source, stun.type_) == (Actor.RED, Actor.BLUE, StatusType.STUN)
        assert (stun.start, stun.end) == (to_ticks(STUN_START), to_ticks(STUN_START) + to_ticks(STUN_SECONDS))

    def test_a_cleanse_cuts_it_short(self, load_champion):
        cleansing_vayne = character(load_champion("vayne"), summonerspells=[cleanse()])
        cleanse_during_stun = Action(actor=Actor.RED, target=Actor.BLUE, action_type=ActionType.S1, delay=0.5)

        response = Simulation(character(load_champion("annie")), cleansing_vayne).do_combo(
            [blue(ActionType.Q), cleanse_during_stun])

        [stun] = [status for status in response.statuses if status.type_ == StatusType.STUN]
        assert stun.end == to_ticks(0.5)


class TestBuffs:

    def test_a_consumed_buff_ends_where_it_was_used(self, load_champion):
        response = Simulation(character(load_champion("annie")), character(load_champion("vayne"))).do_combo(
            [blue(ActionType.Q)])

        [energized] = [buff for buff in response.buffs if buff.name == "pyromania_energized"]
        [stun] = response.statuses
        assert (energized.bearer, energized.source, energized.origin.buff) == (Actor.BLUE, Actor.BLUE, "pyromania_energized")
        assert (energized.start, energized.end) == (0, stun.start)  # the stunning hit uses it up

    def test_stack_changes_are_listed(self, load_champion):
        annie = character(load_champion("annie"), scenario={"pyromania_start": 1})

        response = Simulation(annie, character(load_champion("vayne"))).do_combo([blue(ActionType.W)])

        [pyromania] = [buff for buff in response.buffs if buff.name == "pyromania"]
        assert [stacks for _, stacks in pyromania.stacks] == [1, 2]
        assert pyromania.end is None  # no end: still there when the fight ends


def snapshots(response, actor: Actor) -> list:
    return [snapshot for snapshot in response.stats if snapshot.actor == actor]


def at(response, actor: Actor, tick: int):
    return [snapshot for snapshot in snapshots(response, actor) if snapshot.tick <= tick][-1]


class TestStatSnapshots:

    def test_the_first_is_the_setup(self, load_champion):
        def simulation() -> Simulation:
            return Simulation(character(load_champion("annie")), character(load_champion("vayne")))

        first = snapshots(simulation().do_combo([]), Actor.BLUE)[0]

        assert (first.tick, first.shield) == (0, 0)
        assert first.stats == simulation().setup_info().blue.stats
        assert first.current_hp == first.stats.hp

    def test_a_hit_lowers_the_health_from_its_tick(self, load_champion):
        response = Simulation(character(load_champion("annie")), character(load_champion("vayne"))).do_combo(
            [blue(ActionType.Q)])

        [hit] = [event for event in response.effect_list
                 if any(result.type_ == EffectType.DAMAGE and result.target == Actor.RED for result in event.result)]
        before, after = at(response, Actor.RED, hit.tick - 1), at(response, Actor.RED, hit.tick)
        assert after.tick == hit.tick
        assert round(before.current_hp - after.current_hp) == response.damage

    def test_the_shield_shows_until_it_ends(self, load_champion):
        response = Simulation(character(load_champion("annie")), character(load_champion("vayne"))).do_combo(
            [blue(ActionType.E)])

        shielded = [snapshot for snapshot in snapshots(response, Actor.BLUE) if snapshot.shield > 0]
        assert shielded[0].tick == 0
        assert at(response, Actor.BLUE, to_ticks(3)).shield == 0
        assert at(response, Actor.BLUE, to_ticks(3) - 1).shield > 0

    def test_regeneration_between_actions_shows_at_its_own_ticks(self, load_champion):
        response = Simulation(character(load_champion("annie")), character(load_champion("vayne"))).do_combo(
            [blue(ActionType.Q), blue(ActionType.W, delay=2)])

        regen_ticks = [snapshot.tick for snapshot in snapshots(response, Actor.BLUE)
                       if response.actions[0].end < snapshot.tick < response.actions[1].start]
        assert len(regen_ticks) >= 3
        assert all(tick % to_ticks(0.5) == 0 for tick in regen_ticks)

    def test_unchanged_states_are_left_out(self, load_champion):
        response = Simulation(character(load_champion("annie")), character(load_champion("vayne"))).do_combo(
            [blue(ActionType.Q), blue(ActionType.W, delay=2)])

        for actor in (Actor.BLUE, Actor.RED):
            states = [snapshot.dict(exclude={"tick"}) for snapshot in snapshots(response, actor)]
            assert all(earlier != later for earlier, later in zip(states, states[1:]))
            ticks = [snapshot.tick for snapshot in snapshots(response, actor)]
            assert ticks == sorted(set(ticks))


class TestSetupInfo:

    def test_stats_see_the_scenario(self, load_champion):
        def veigar_ap(stacks: int) -> float:
            veigar = character(load_champion("veigar"), scenario={"veigar_stacks": stacks})
            return Simulation(veigar, character(load_champion("vayne"))).setup_info().blue.stats.ap

        assert veigar_ap(50) == veigar_ap(0) + 50

    def test_stats_are_the_characters(self, load_champion):
        vayne = character(load_champion("vayne"))

        stats = Simulation(character(load_champion("annie")), vayne).setup_info().red.stats

        assert stats.attack_speed == vayne._get_attackspeed()
        assert (stats.resource, stats.resource_max) == (CostResource.MANA, vayne._max_resource())

    def test_bonus_is_total_minus_base(self, load_champion, load_item):
        model = load_champion("vayne")
        vayne = Character(model, 6, RANK, [load_item("blade_of_the_ruined_king")])

        setup = Simulation(character(load_champion("annie")), vayne).setup_info().red

        assert setup.base.ad == model.ad + model.ad_per_lvl * stat_growth(6)
        assert setup.stats.ad - setup.base.ad == 40
        assert (setup.base.attack_speed, setup.base.attack_range) == (model.attackspeed, model.attackrange)
        assert setup.stats.bonus_attack_speed == 0.25 + model.attackspeed_per_lvl * stat_growth(6)
        assert (setup.stats.life_steal, setup.stats.omnivamp, setup.stats.tenacity) == (0.1, 0, 0)

    def test_input_bounds_are_evaluated_for_the_build(self, load_champion):
        model = load_champion("vayne")
        model.e.inputs[0].max = "rank + 1"

        [terrain] = Simulation(character(load_champion("annie")), character(model)).setup_info().red.inputs

        assert (terrain.name, terrain.slot, terrain.origin.name, terrain.min, terrain.max) == ("terrain", ActionType.E, "E", 0, RANK.e + 1)

    def test_an_open_bound_is_none(self, load_champion):
        [stacks] = Simulation(character(load_champion("veigar")), character(load_champion("vayne"))).setup_info().blue.inputs

        assert (stacks.min, stacks.max) == (0, None)

    def test_the_lenient_setup_leaves_out_what_doesnt_fit(self, load_champion):
        annie = character(load_champion("annie"), strict_scenario=False,
                          scenario={"removed_items_input": 1, "pyromania_start": [1, 2], "terrain": 1})

        assert annie.scenario == {"pyromania_start": 4}  # the default
