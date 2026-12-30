"""Both champions act at the same time: each one's actions run in their order, a cast only locks its own caster."""
from src.server.models.enums import ActionType, Actor, Comparison, EffectType, Target, to_ticks
from src.server.models.request import Action, Rank
from src.server.models.rule import Buff, Condition, Rule, Stage
from src.server.simulation.character import Character
from src.server.simulation.simulation import Simulation


def blue(action_type: ActionType, delay: float = 0) -> Action:
    return Action(actor=Actor.BLUE, target=Actor.RED, action_type=action_type, delay=delay)


def red(action_type: ActionType, delay: float = 0) -> Action:
    return Action(actor=Actor.RED, target=Actor.BLUE, action_type=action_type, delay=delay)


def champion(load_champion, name: str, **scenario) -> Character:
    return Character(load_champion(name), 6, Rank(q=1, w=1, e=1, r=1), [], scenario=scenario)


def windup_ticks(character: Character) -> int:
    return to_ticks(character.windup_time(1 / character._get_attackspeed()))


def attack_hits(sim: Simulation, actor: Actor) -> list[int]:
    return [event.tick for event in sim.effect_list for result in event.result
            if result.actor == actor and result.source == ActionType.BA and result.type_ == EffectType.DAMAGE]


def test_the_enemy_acts_during_a_cast(load_champion):
    darius = champion(load_champion, "darius")
    sim = Simulation(champion(load_champion, "annie"), darius)

    sim.do_combo([blue(ActionType.Q), red(ActionType.BA)])

    assert attack_hits(sim, Actor.RED) == [windup_ticks(darius)]  # from tick 0, not after Annie's 0.25 s cast


def test_a_delay_counts_from_the_champions_own_previous_action(load_champion):
    darius = champion(load_champion, "darius")
    # Without Pyromania's stun, which would cancel the attack's windup.
    sim = Simulation(champion(load_champion, "annie", pyromania_start=0), darius)

    sim.do_combo([blue(ActionType.Q), blue(ActionType.W), red(ActionType.BA, delay=0.1)])

    assert attack_hits(sim, Actor.RED) == [to_ticks(0.1) + windup_ticks(darius)]


def test_the_order_between_the_champions_doesnt_matter(load_champion):
    def run(combo: list[Action]):
        response = Simulation(champion(load_champion, "annie"), champion(load_champion, "darius")).do_combo(combo)
        # Casts starting in the same tick are numbered in list order, so only their instance ids may differ.
        return response.damage, [(event.tick, [result.copy(update={"cast": None}) for result in event.result])
                                 for event in response.effect_list]

    interleaved = run([red(ActionType.BA), blue(ActionType.Q), red(ActionType.BA), blue(ActionType.W)])

    assert interleaved == run([blue(ActionType.Q), blue(ActionType.W), red(ActionType.BA), red(ActionType.BA)])


def test_a_stage_condition_can_wait_for_the_enemys_action(load_champion):
    # Q may only start against a marked target, and only Darius' attack on Vayne marks him.
    vayne = load_champion("vayne")
    vayne.passive.buffs.append(Buff(name="marked"))
    vayne.passive.rules.append(Rule.parse_obj({"trigger": "on_get_hit", "actions": [
        {"type_": "ApplyBuff", "props": {"buff": "marked", "target": "target"}}]}))
    vayne.q.stages[0].conditions = [Condition(actor=Target.TARGET, key="stacks_marked", comparison=Comparison.GE, value="1")]
    darius = champion(load_champion, "darius")
    sim = Simulation(Character(vayne, 6, Rank(q=1, w=1, e=1, r=1), []), darius)

    sim.do_combo([blue(ActionType.Q), red(ActionType.BA, delay=1)])

    [hit] = attack_hits(sim, Actor.RED)
    assert hit == to_ticks(1) + windup_ticks(darius)
    assert sim.last_action_tick == hit  # Q starts once the hit has marked Darius


class TestUsableDuringCasts:
    """Vayne Q with a recast that may start during E's cast time (Lux E's detonation during R)."""

    def vayne(self, load_champion, during_casts: bool = True) -> Character:
        vayne = load_champion("vayne")
        vayne.e.cast_time = "1"
        vayne.q.stages = [Stage(cast_time="0"),
                          Stage(cast_time="0", recast_window="10", usable_during_casts=during_casts)]
        vayne.q.buffs, vayne.q.cooldown_starts_after = [], None
        return Character(vayne, 6, Rank(q=1, w=1, e=1, r=1), [])

    def starts(self, load_champion, combo: list[Action], **options) -> list[int]:
        sim = Simulation(self.vayne(load_champion, **options), champion(load_champion, "darius"))
        return [timing.start for timing in sim.do_combo(combo).actions]

    def test_the_recast_starts_during_another_cast(self, load_champion):
        assert self.starts(load_champion, [blue(ActionType.Q), blue(ActionType.E), blue(ActionType.Q)]) == [0, 0, 0]

    def test_the_timing_says_which_stage_ran(self, load_champion):
        sim = Simulation(self.vayne(load_champion), champion(load_champion, "darius"))
        response = sim.do_combo([blue(ActionType.Q), blue(ActionType.E), blue(ActionType.Q)])
        assert [timing.stage for timing in response.actions] == [0, 0, 1]

    def test_without_the_flag_it_waits_for_the_cast(self, load_champion):
        combo = [blue(ActionType.Q), blue(ActionType.E), blue(ActionType.Q)]
        assert self.starts(load_champion, combo, during_casts=False) == [0, 0, to_ticks(1)]

    def test_its_delay_counts_from_the_casts_start(self, load_champion):
        combo = [blue(ActionType.Q), blue(ActionType.E), blue(ActionType.Q, delay=0.5)]
        assert self.starts(load_champion, combo) == [0, 0, to_ticks(0.5)]

    def test_the_next_action_still_waits_for_the_cast(self, load_champion):
        combo = [blue(ActionType.Q), blue(ActionType.E), blue(ActionType.Q), blue(ActionType.BA, delay=0.1)]
        assert self.starts(load_champion, combo)[-1] == to_ticks(1) + to_ticks(0.1)

    def test_a_first_cast_without_the_flag_waits(self, load_champion):
        assert self.starts(load_champion, [blue(ActionType.E), blue(ActionType.Q)]) == [0, to_ticks(1)]

    def test_it_starts_during_a_windup_and_the_attack_still_lands(self, load_champion):
        sim = Simulation(self.vayne(load_champion), champion(load_champion, "darius"))

        response = sim.do_combo([blue(ActionType.Q), blue(ActionType.BA), blue(ActionType.Q)])

        assert [timing.start for timing in response.actions] == [0, 0, 0]
        assert len(attack_hits(sim, Actor.BLUE)) == 1
