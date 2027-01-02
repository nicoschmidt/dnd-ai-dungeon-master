"""The dice the code rolls, and the record of every roll.

The code rolls for the opponents, for the damage of an effect and on the adventure's tables,
never for a player character (docs/domain/combat.md). The random source is injected: seeded per session at
the table, a fixed sequence in tests.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from .results import Refused

Mode = Literal["normal", "advantage", "disadvantage"]


class RandomSource(Protocol):
    """Anything that rolls like `random.Random.randint`, inclusive at both ends."""

    def randint(self, a: int, b: int) -> int: ...


@dataclass(frozen=True)
class RollRecord:
    """One roll, complete enough to check it by hand."""

    purpose: str
    expression: str
    dice: tuple[int, ...]
    """Every die as it fell."""
    kept: tuple[int, ...]
    """The dice that count: with advantage or disadvantage, one of two; on a table, the last."""
    modifier: int
    mode: Mode
    total: int


def _with_modifier(dice: str, modifier: int) -> str:
    return f"{dice}{modifier:+d}" if modifier else dice


def shuffled[T](source: RandomSource, items: Sequence[T]) -> list[T]:
    """The items in an order the source draws, every order as likely as any other."""
    order = list(items)
    for last in range(len(order) - 1, 0, -1):
        drawn = source.randint(0, last)
        order[last], order[drawn] = order[drawn], order[last]
    return order


def roll_d20(
    source: RandomSource, purpose: str, modifier: int, mode: Mode = "normal"
) -> RollRecord:
    """A d20 test: one die, or the higher or lower of two."""
    if mode == "normal":
        dice = (source.randint(1, 20),)
        kept = dice
        expression = "1d20"
    else:
        dice = (source.randint(1, 20), source.randint(1, 20))
        kept = (max(dice),) if mode == "advantage" else (min(dice),)
        expression = "2d20kh1" if mode == "advantage" else "2d20kl1"
    return RollRecord(
        purpose=purpose,
        expression=_with_modifier(expression, modifier),
        dice=dice,
        kept=kept,
        modifier=modifier,
        mode=mode,
        total=kept[0] + modifier,
    )


def roll_dice(
    source: RandomSource, purpose: str, count: int, sides: int, modifier: int = 0
) -> RollRecord:
    """`count` dice of `sides` sides, summed, plus the modifier once."""
    dice = tuple(source.randint(1, sides) for _ in range(count))
    return RollRecord(
        purpose=purpose,
        expression=_with_modifier(f"{count}d{sides}", modifier),
        dice=dice,
        kept=dice,
        modifier=modifier,
        mode="normal",
        total=sum(dice) + modifier,
    )


def parse_dice(expression: str) -> tuple[int, int, int]:
    """`2d6+1` as its count, sides and modifier: (2, 6, 1)."""
    match = re.fullmatch(r"([0-9]+)d([0-9]+)([+-][0-9]+)?", expression)
    if match is None:
        raise ValueError(f"not a dice expression: {expression!r}")
    return int(match[1]), int(match[2]), int(match[3] or 0)


def roll_expression(source: RandomSource, purpose: str, expression: str) -> RollRecord:
    """A dice expression such as `1d4+1`, rolled."""
    count, sides, modifier = parse_dice(expression)
    return roll_dice(source, purpose, count, sides, modifier)


DICE_ON_THE_TABLE = (4, 6, 8, 10, 12, 20, 100)
MOST_DICE = 40
MOST_ADDED = 100


def roll_effect(source: RandomSource, purpose: str, expression: str) -> RollRecord | Refused:
    """The damage dice of an effect, as the dungeon master read them in a text.

    Nothing has checked them before, as the package's schema checks an attack's. So what
    cannot be an effect's dice is refused, and nothing is rolled.
    """
    try:
        count, sides, modifier = parse_dice(expression)
    except ValueError:
        return Refused(f"{expression!r} is not dice. Write them as 4d8 or 2d6+3.")
    if sides not in DICE_ON_THE_TABLE:
        known = ", ".join(f"d{die}" for die in DICE_ON_THE_TABLE)
        return Refused(f"There is no d{sides}. Dice: {known}.")
    if not 1 <= count <= MOST_DICE:
        return Refused(f"An effect rolls 1 to {MOST_DICE} dice, not {count}.")
    if abs(modifier) > MOST_ADDED:
        return Refused(f"An effect adds at most {MOST_ADDED} to its dice, not {modifier}.")
    return roll_dice(source, purpose, count, sides, modifier)
