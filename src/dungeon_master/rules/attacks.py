"""Attacks: the player's, reported as a total, and the opponent's, rolled by the code."""

from dataclasses import dataclass
from typing import Literal

from .damage import DamageType
from .dice import Mode, RandomSource, RollRecord, roll_d20, roll_dice

AttackOutcome = Literal["miss", "hit", "critical_hit"]


def resolve_player_attack(
    total: int, natural_roll: int | None, armour_class: int
) -> AttackOutcome:
    """A natural 1 misses and a natural 20 is a critical hit, whatever the total."""
    if natural_roll == 1:
        return "miss"
    if natural_roll == 20:
        return "critical_hit"
    return "hit" if total >= armour_class else "miss"


@dataclass(frozen=True)
class DamagePart:
    """One type of damage in a hit, with its own dice."""

    dice: int
    sides: int
    modifier: int
    type: DamageType


@dataclass(frozen=True)
class AttackProfile:
    """One of the opponent's attacks, as its stat block declares it."""

    name: str
    bonus: int
    damage_dice: int
    damage_sides: int
    damage_modifier: int
    damage_type: DamageType
    further_damage: tuple[DamagePart, ...] = ()
    """What the same hit deals beside it, such as the fire in a burning bite."""

    @property
    def damage(self) -> tuple[DamagePart, ...]:
        """Every part of the damage, as the stat block lists them."""
        first = DamagePart(
            self.damage_dice, self.damage_sides, self.damage_modifier, self.damage_type
        )
        return (first, *self.further_damage)


@dataclass(frozen=True)
class RolledDamage:
    """One part of a hit's damage, as it was rolled."""

    type: DamageType
    roll: RollRecord

    @property
    def amount(self) -> int:
        """Never negative."""
        return max(0, self.roll.total)


@dataclass(frozen=True)
class OpponentAttackResult:
    outcome: AttackOutcome
    attack_roll: RollRecord
    parts: tuple[RolledDamage, ...] = ()
    """The damage of a hit, by type. None on a miss."""

    @property
    def damage(self) -> int:
        """The sum of the parts, before the target's temporary hit points."""
        return sum(part.amount for part in self.parts)

    @property
    def rolls(self) -> tuple[RollRecord, ...]:
        return (self.attack_roll, *(part.roll for part in self.parts))


def opponent_attack(
    source: RandomSource,
    attack: AttackProfile,
    target_armour_class: int,
    mode: Mode = "normal",
) -> OpponentAttackResult:
    """Roll to hit and, on a hit, every part of the damage.

    On a critical hit the dice of every part count twice, its modifier once.
    """
    attack_roll = roll_d20(source, f"{attack.name}: attack", attack.bonus, mode)
    outcome = resolve_player_attack(attack_roll.total, attack_roll.kept[0], target_armour_class)
    if outcome == "miss":
        return OpponentAttackResult(outcome, attack_roll)
    times = 2 if outcome == "critical_hit" else 1
    several = len(attack.damage) > 1
    parts = []
    for part in attack.damage:
        what = f"{part.type} damage" if several else "damage"
        roll = roll_dice(
            source, f"{attack.name}: {what}", part.dice * times, part.sides, part.modifier
        )
        parts.append(RolledDamage(part.type, roll))
    return OpponentAttackResult(outcome, attack_roll, tuple(parts))
