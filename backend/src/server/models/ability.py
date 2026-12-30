from typing import ClassVar

from pydantic import BaseModel, validator

from src.server.models.change import Change
from src.server.models.image import Image
from src.server.models.pet import Pet
from src.server.models.rule import Buff, Formula, IconKey, Input, Rule, SpellName, Stage, StatModifier, StrictModel

from src.server.models.enums import ActionType, ActiveType, CooldownStage, CostResource, RecastFrom, SetupHook




class DashHint(StrictModel):
    """A suggestion for the stage's dash: CDragon marks dashes, the wiki has distance and speed for some (not Pounce)."""
    distance: Formula | None = None
    speed: Formula | None = None


class Ability(StrictModel):
    name: str
    cost: Formula = "0"
    cost_resource: CostResource = CostResource.NONE  # paid when the cast starts
    cooldown: Formula = "0"
    cast_time: Formula = "0"
    recharge: Formula = "0"
    charges: Formula = "0"  # 0: no charges, `recharge` is the time per charge
    cooldown_starts_after: Formula | None = None
    cooldown_starts_on_cast: bool = False
    cooldown_from: CooldownStage = CooldownStage.FIRST
    recast_window_from: RecastFrom = RecastFrom.PREVIOUS  # `recast_delay` always counts from the previous cast
    usable_during_cc: bool = False  # Cleanse: only suppression and stasis block it
    counts_as_cast: bool = True  # False: no on-cast effects (Nidalee's form swap doesn't grant Spellblade)
    blocked_by_spell_shield: bool = False  # the default for its rules; the loader reads the wiki's `spellshield`
    stages: list[Stage] = []
    rules: list[Rule] = []
    stats: list[StatModifier] = []
    buffs: list[Buff] = []
    inputs: list[Input] = []
    pets: list[Pet] = []
    assumptions: list[str] = []  # what we assumed where data was missing, shown to the user
    values: dict[str, str] = {}  # loader-owned named values (BaseDamage, TotalDamage, ...), overwritten every patch
    tooltip: str = ""  # loader-owned, Riot's text with @Name@ placeholders for the values
    tooltip_strings: dict[str, str] = {}  # loader-owned, the texts `tooltip` includes with {{ key }}, by lower-case key
    dash_hint: DashHint | None = None  # loader-owned, for the editor
    raw_stats: dict[str, str] = {}
    changes: list[Change] = []
    validated: bool = False

    # Every field is in exactly one set (tests/test_ownership.py): the admin PUT takes only HAND_MADE from the request.
    # cost, cooldown, ... start with the loader's defaults (initial_structure), but are hand-owned afterwards.
    HAND_MADE: ClassVar[frozenset[str]] = frozenset({
        "cost", "cost_resource", "cooldown", "cast_time", "recharge", "charges", "cooldown_starts_after",
        "cooldown_starts_on_cast", "cooldown_from", "recast_window_from", "usable_during_cc", "counts_as_cast", "blocked_by_spell_shield", "stages", "rules",
        "stats", "buffs", "inputs", "pets", "assumptions", "validated"})
    NESTED: ClassVar[frozenset[str]] = frozenset()
    LOADER_OWNED: ClassVar[frozenset[str]] = frozenset({
        "name", "values", "tooltip", "tooltip_strings", "dash_hint", "raw_stats", "changes"})



class ChampionAbility(Ability):
    maxrank: int
    image: Image
    # Always rank 1, whatever the points in its slot: Aphelios' points buy stats (`rank_q` = his AD ranks).
    unranked: bool = False
    # The champion level each rank needs (Q: 1, 3, 5, 7, 9; R: 6, 11, 16). Empty on extra abilities: they use `rank_from`'s.
    rank_levels: list[int] = []
    # Levels at which a script grants the next rank without an ability point (Yuumi's W at 1, Aphelios' R at 6/11/16).
    free_rank_levels: list[int] = []
    # Code run when the Character is built, for what data can't say (Hijack: the opponent's R as an extra ability).
    setup: SetupHook | None = None

    HAND_MADE: ClassVar[frozenset[str]] = Ability.HAND_MADE | {"unranked", "free_rank_levels", "setup"}
    LOADER_OWNED: ClassVar[frozenset[str]] = Ability.LOADER_OWNED | {"maxrank", "image", "rank_levels"}


class ExtraAbility(ChampionAbility):
    """An ability a buff puts on Q/W/E/R (Nidalee's cougar form, later Hwei's subcasts)."""
    key: str  # what Buff.replaces points to, e.g. "takedown"
    rank_from: ActionType  # whose ability points it uses (Nidalee's cougar abilities: R); ignored when `unranked`
    icon: IconKey | None = None  # a key of Champion.icons; the loader points `image` to it every patch
    # The CDragon spell (`mScriptName`, e.g. "Takedown") whose name, tooltip and values the loader keeps up to date.
    # Numbers that live in the `rank_from` slot's spell (Takedown's damage is R's) stay references like `r.X`.
    spell: SpellName | None = None

    # The loader sets max ranks only for Q/W/E/R; an extra ability's is entered by hand.
    HAND_MADE: ClassVar[frozenset[str]] = ChampionAbility.HAND_MADE | {"key", "rank_from", "icon", "spell", "maxrank"}
    LOADER_OWNED: ClassVar[frozenset[str]] = ChampionAbility.LOADER_OWNED - {"maxrank"}

    @validator("rank_from")
    def rank_from_has_ranks(cls, slot: ActionType) -> ActionType:
        if slot not in (ActionType.Q, ActionType.W, ActionType.E, ActionType.R):
            raise ValueError(f"rank_from must be Q, W, E or R, not '{slot.value}'")
        return slot


class ItemActive(Ability):
    type_: ActiveType
    unique: bool = False



class ShortChampionAbility(BaseModel):
    name: str
    maxrank: int
    rank_levels: list[int] = []
    free_rank_levels: list[int] = []
    image: Image
    stage_images: list[Image | None] = []  # per stage its own icon's image; None shows the ability's
    validated: bool