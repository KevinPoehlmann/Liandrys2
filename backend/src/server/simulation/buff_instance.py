from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from src.server.models.enums import ActionType, Actor
from src.server.models.rule import Buff

if TYPE_CHECKING:
    from src.server.simulation.character import Character


@dataclass
class BuffInstance:
    definition: Buff
    source: "Character"
    slot: ActionType
    stacks: int
    start: int
    end: int | None
    last_interval: int | None = None
    next_interval: int | None = None
    rate: float = 1.0  # how fast the duration runs out, see Buff.slowed_while
    duration: int = 0  # ticks of the last (re)application at rate 1, for `elapsed_<buff>`
    applied: int = 0  # tick of the last (re)application; `start` stays the first, for the interval rhythm
    snapshots: dict[int, float] = field(default_factory=dict)  # values of snapshot stat modifiers, by index
    cast: int | None = None  # the cast instance that applied it last; its interval ticks belong to that cast
    values: dict[str, float] = field(default_factory=dict)  # the applying cast's parameters (Tides of Blood's charge)
    against: Actor | None = None  # a damage block works only against whoever triggered it (Bone Plating); None = anyone
    blocked_casts: set[int] = field(default_factory=set)

    @property
    def decays(self) -> bool:
        """Its end takes only one stack (`stack_decay`), so it isn't the buff's last."""
        return self.stacks > 1 and self.definition.stack_decay is not None
