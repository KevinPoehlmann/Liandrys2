"""Setup hooks: code that changes what a champion has, run once when the Character is built.

A hook gets the champion and its opponent and returns a changed copy. It never touches the simulation's state, so the
simulation stays in charge of time (docs/ability-system.md, "Escape hatch")."""
import ast
from typing import Callable, Iterator, NamedTuple

from src.server.models.ability import ChampionAbility, ExtraAbility
from src.server.models.champion import NewChampion
from src.server.models.enums import ActionType, CostResource, RuleActionType, SetupHook
from src.server.simulation.exceptions import NotSupportedError

HIJACKED_KEY = "hijacked_ultimate"
AP_VARIABLES = {"ap", "bonus_ap", "owner_ap", "owner_bonus_ap"}
BUFF_ACTIONS = {RuleActionType.APPLY_BUFF, RuleActionType.REMOVE_BUFF, RuleActionType.TOGGLE_BUFF}
# Loader texts and lists of names, no formulas.
NOT_FORMULAS = {"name", "tooltip", "tooltip_strings", "assumptions", "changes", "raw_stats", "image", "dash_hint"}


class Setup(NamedTuple):
    champion: NewChampion
    ad_to_ap: frozenset[str] = frozenset()  # keys of extra abilities whose AD ratios scale with AP instead


SetupFunction = Callable[[NewChampion, NewChampion | None], Setup]
SETUP_HOOKS: dict[SetupHook, SetupFunction] = {}


def setup_hook(name: SetupHook) -> Callable[[SetupFunction], SetupFunction]:
    def register(function: SetupFunction) -> SetupFunction:
        SETUP_HOOKS[name] = function
        return function
    return register


def run_setup_hooks(champion: NewChampion, opponent: NewChampion | None) -> Setup:
    setup = Setup(champion)
    for container in champion.containers:
        if getattr(container, "setup", None) is not None:
            changed = SETUP_HOOKS[container.setup](setup.champion, opponent)
            setup = Setup(changed.champion, setup.ad_to_ap | changed.ad_to_ap)
    return setup


@setup_hook(SetupHook.SYLAS_HIJACK)
def sylas_hijack(champion: NewChampion, opponent: NewChampion | None) -> Setup:
    """Hijack's buff puts the opponent's R on R: Sylas casts it with Hijack's rank and his own stats, for free."""
    if opponent is None:
        # The data checks have no opponent: Hijack's buff still finds its extra ability, which has nothing to cast.
        empty = ExtraAbility(name="Hijacked ultimate", maxrank=champion.r.maxrank, image=champion.r.image,
                             key=HIJACKED_KEY, rank_from=ActionType.R)
        return Setup(_with_stolen(champion, empty))
    ultimate = opponent.r
    _check_stealable(opponent.name, ultimate)
    # Its own cooldown doesn't matter: once it's cast, R is Hijack again and restarts Hijack's cooldown (single_use).
    stolen = ExtraAbility(**_without_foreign_buffs(ultimate.dict(), _own_buffs(ultimate)) | {
        "key": HIJACKED_KEY, "rank_from": ActionType.R, "cost": "0", "cost_resource": CostResource.NONE,
        "cooldown": "0", "cooldown_starts_after": None, "rank_levels": [], "free_rank_levels": []})
    converted = frozenset() if scales_with_ap(ultimate) else frozenset({HIJACKED_KEY})
    return Setup(_with_stolen(champion, stolen, opponent), converted)


def _check_stealable(name: str, ultimate: ChampionAbility) -> None:
    if ultimate.setup is not None:
        raise NotSupportedError(f"Hijack can't steal {name}'s {ultimate.name} yet (a setup hook of its own)")
    if any(buff.replaces for buff in ultimate.buffs):
        # Shape-shifting ults replace the basic abilities with ones Sylas doesn't have (Cougar Form, Mantra, UPGRADE!!!).
        raise NotSupportedError(f"Hijack can't steal {name}'s {ultimate.name} yet: it replaces abilities")


def _with_stolen(champion: NewChampion, stolen: ExtraAbility, opponent: NewChampion | None = None) -> NewChampion:
    # The stolen rules fly the opponent's missiles and summon its pets.
    update = {"extra_abilities": champion.extra_abilities + [stolen]}
    if opponent is not None:
        update |= {"missiles": opponent.missiles | champion.missiles,
                   "pet_records": opponent.pet_records | champion.pet_records}
    return champion.copy(update=update)


def _own_buffs(ability: ChampionAbility) -> set[str]:
    return {buff.name for buff in ability.buffs} | {buff.name for pet in ability.pets for buff in pet.passive.buffs}


def _without_foreign_buffs(data: object, own: set[str]) -> object:
    """Drops the actions on the opponent's other buffs: Riot's copy leaves them out too (Noxian Guillotine without
    Hemorrhage, Pyroclasm without Blaze), and Sylas doesn't have them."""
    if isinstance(data, list):
        return [_without_foreign_buffs(entry, own) for entry in data]
    if not isinstance(data, dict):
        return data
    cleaned = {key: _without_foreign_buffs(value, own) for key, value in data.items()}
    if isinstance(cleaned.get("actions"), list):
        cleaned["actions"] = [action for action in cleaned["actions"]
                              if action["type_"] not in BUFF_ACTIONS or action["props"]["buff"] in own]
    return cleaned


def scales_with_ap(ability: ChampionAbility) -> bool:
    """Whether any formula of the ability reads AP; Hijack converts AD ratios only of ults without (wiki)."""
    return not AP_VARIABLES.isdisjoint(_variables(ability.dict(exclude=NOT_FORMULAS)))


def _variables(value: object) -> Iterator[str]:
    if isinstance(value, dict):
        for entry in value.values():
            yield from _variables(entry)
    elif isinstance(value, list):
        for entry in value:
            yield from _variables(entry)
    elif isinstance(value, str):
        try:
            tree = ast.parse(value, mode="eval")
        except SyntaxError:
            return  # a name or a text, not a formula
        yield from (node.id for node in ast.walk(tree) if isinstance(node, ast.Name))
