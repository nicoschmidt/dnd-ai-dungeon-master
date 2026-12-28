"""The encounter's bookkeeping: attacks per turn, the next turn, and the outcome."""

from collections.abc import Sequence, Set
from dataclasses import dataclass
from typing import Literal

from .results import Refused

Outcome = Literal[
    "opponent_defeated",
    "opponent_fled",
    "party_fled",
    "party_defeated",
    "parley",
]


def check_attack_allowed(attacks_made: int, attacks_per_turn: int) -> Refused | None:
    """A multiattack is one call per attack, and no more than the stat block declares."""
    if attacks_made >= attacks_per_turn:
        return Refused(
            f"The opponent has made all {attacks_per_turn} of its attacks this turn."
        )
    return None


def next_turn(can_act: Sequence[bool], current: int | None, round: int) -> tuple[int, int]:
    """(next combatant's index, round). After the last combatant a new round begins.

    `can_act` holds, for each place in the turn order, whether that combatant
    still takes turns: an opponent that is down or has left does not, and is
    passed over.
    """
    if not any(can_act):
        raise ValueError("nobody in the turn order can act")
    index, round = (0, max(round, 1)) if current is None else (current + 1, round)
    while True:
        if index >= len(can_act):
            index, round = 0, round + 1
        if can_act[index]:
            return index, round
        index += 1


@dataclass(frozen=True)
class OpponentStatus:
    name: str
    current_hit_points: int
    left: bool = False


@dataclass(frozen=True)
class CharacterStatus:
    name: str
    current_hit_points: int
    conditions: Set[str]

    @property
    def conscious(self) -> bool:
        return self.current_hit_points > 0 and not {"unconscious", "dead"} & set(self.conditions)


def check_outcome(
    outcome: Outcome, opponents: Sequence[OpponentStatus], party: Sequence[CharacterStatus]
) -> Refused | None:
    """Refuse an outcome the state contradicts, so the two cannot disagree.

    `opponent_defeated` means every opponent that has not left the fight is
    down, and at least one is.
    """
    standing = [o for o in opponents if o.current_hit_points > 0 and not o.left]
    if outcome == "opponent_defeated" and standing:
        return Refused(
            "Still standing: "
            + ", ".join(f"{o.name} ({o.current_hit_points} hit points)" for o in standing)
            + "."
        )
    if outcome == "opponent_defeated" and all(o.current_hit_points > 0 for o in opponents):
        return Refused("No opponent is down: all of them have left the fight.")
    if outcome == "party_defeated":
        conscious = [c.name for c in party if c.conscious]
        if conscious:
            return Refused(f"Still conscious: {', '.join(conscious)}.")
    return None
