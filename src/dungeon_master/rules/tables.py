"""Rolling on a random table of the adventure (docs/adventure-package.md)."""

from collections.abc import Sequence
from dataclasses import replace

from .dice import RandomSource, RollRecord, roll_expression


def roll_on_table(
    source: RandomSource, purpose: str, expression: str, rows: Sequence[tuple[int, int]]
) -> RollRecord:
    """Roll until the result is in one of `rows`, given as the results each covers, inclusive.

    Rolling again is what a group does at the table when a row has come up before,
    and it leaves every other row its share of the die. The record has every die as
    it fell, and keeps those of the last roll. At least one row must be possible.
    """
    dice: tuple[int, ...] = ()
    while True:
        roll = roll_expression(source, purpose, expression)
        dice += roll.dice
        if any(first <= roll.total <= last for first, last in rows):
            return replace(roll, dice=dice)
