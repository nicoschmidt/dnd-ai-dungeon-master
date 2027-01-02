"""What a tool handler works with."""

from collections.abc import Callable
from dataclasses import dataclass

from ..adventure.models import Location, Quest
from ..adventure.repository import AdventureRepository
from ..rules.dice import RandomSource
from ..session.holding import Holding
from ..session.state import SessionState


@dataclass(frozen=True)
class ToolContext:
    """The session's state, the adventure it draws on, and the dice the code rolls.

    The dice are the session's seeded random source: the code rolls only for
    the opponent and on the adventure's tables, and every roll goes back to the
    model in the tool's result.
    """

    state: SessionState
    adventure: AdventureRepository
    dice: RandomSource
    holds: Callable[[], Holding] = Holding
    """What the game has right now: in one that plays the adventure, it grows (ADR-0012)."""

    @property
    def places(self) -> tuple[Location, ...]:
        """The locations the game plays at (ADR-0011); none in the built-in fight."""
        return self.holds().places

    @property
    def quests(self) -> tuple[Quest, ...]:
        """The quests of the game. One that is not available yet is not among them."""
        return self.holds().quests

    @property
    def location(self) -> Location | None:
        """The one the party is at."""
        return next((p for p in self.places if p.id == self.state.location), None)
