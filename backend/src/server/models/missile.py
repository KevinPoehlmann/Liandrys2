from typing import ClassVar

from pydantic import BaseModel


class Missile(BaseModel):
    """A champion's missile from its CommunityDragon spell object (`mMissileSpec.movementComponent`).

    The main spell's `missileSpeed` is often outdated (Ahri Q 1100); these matched every practice-tool measurement.
    """
    movement: str  # CDragon's kind: FixedSpeedMovement, AcceleratingMovement, FixedTimeMovement, CircleMovement, ...
    speed: float = 0  # the start speed
    acceleration: float = 0  # negative = decelerating (Ahri Q)
    min_speed: float = 0
    max_speed: float = 0
    travel_time: float | None = None  # FixedTimeMovement: the same flight time at every distance (Jinx E)
    range: float = 0  # the spell's cast range; 25000 = unlimited
    width: float = 0  # the line width of skillshots; 0 for targeted missiles
    other: dict[str, float] = {}  # the numbers of a kind the simulation can't fly (CircleMovement: mLinearVelocity, ...)

    SIMULATED: ClassVar[tuple[str, ...]] = ("FixedSpeedMovement", "AcceleratingMovement", "FixedTimeMovement")


def missiles_named(value) -> set[str]:
    """The missiles the rules and buffs fly, anywhere in a container (stages, buffs, pets)."""
    if isinstance(value, BaseModel):
        value = value.dict()
    if isinstance(value, dict):
        own = {value[key] for key in ("missile", "attack_missile") if isinstance(value.get(key), str)}
        return own.union(*(missiles_named(item) for item in value.values()))
    if isinstance(value, list):
        return set().union(*(missiles_named(item) for item in value))
    return set()
