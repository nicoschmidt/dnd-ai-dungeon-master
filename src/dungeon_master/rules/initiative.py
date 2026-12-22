"""The turn order, from the reported and the rolled initiative."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import groupby
from typing import Literal


@dataclass(frozen=True)
class InitiativeEntry:
    id: str
    kind: Literal["character", "opponent"]
    total: int
    dexterity_modifier: int


def turn_order(entries: Sequence[InitiativeEntry]) -> list[InitiativeEntry]:
    """Highest total first.

    `entries` lists the characters in the order reported and the opponents in
    the order they were listed; opponents of one stat block share a roll, and
    so stay together, in their order. Within a tie, the opponents go by
    Dexterity modifier, highest first, and each character goes before the
    first of them whose modifier is not higher than its own: a tie on the
    modifier too goes to the character. Characters placed in the same gap keep
    their reported order.
    """
    by_total = sorted(entries, key=lambda e: -e.total)  # stable: keeps the given order
    order: list[InitiativeEntry] = []
    for _, tied in groupby(by_total, key=lambda e: e.total):
        group = list(tied)
        opponents = sorted(
            (e for e in group if e.kind == "opponent"), key=lambda e: -e.dexterity_modifier
        )
        gaps: list[list[InitiativeEntry]] = [[] for _ in range(len(opponents) + 1)]
        for character in (e for e in group if e.kind == "character"):
            gap = next(
                (i for i, o in enumerate(opponents)
                 if character.dexterity_modifier >= o.dexterity_modifier),
                len(opponents),
            )
            gaps[gap].append(character)
        for gap, opponent in zip(gaps, opponents, strict=False):
            order.extend(gap)
            order.append(opponent)
        order.extend(gaps[-1])
    return order
