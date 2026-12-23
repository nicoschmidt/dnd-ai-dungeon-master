"""The story: the table's events that tell it, without the state beside it.

Three readers: the saved game keeps it, a new agent session is told it, and
the session asks what became of its last turn.
"""

from collections.abc import Iterable
from typing import Annotated

from pydantic import Field

from .contract import (
    NarrationDelta,
    ReadAloudRevealed,
    Shown,
    TableError,
    TableEvent,
    TurnFinished,
    TurnStarted,
)

StoryEvent = Annotated[
    TurnStarted | NarrationDelta | ReadAloudRevealed | Shown | TableError | TurnFinished,
    Field(discriminator="type"),
]


def story(events: Iterable[TableEvent]) -> list[StoryEvent]:
    """The finished turns, with the pieces of narration between two other events joined."""
    told: list[StoryEvent] = []
    finished = 0
    for event in events:
        match event:
            case NarrationDelta() if told and isinstance(told[-1], NarrationDelta):
                told[-1] = event.model_copy(update={"text": told[-1].text + event.text})
            case (
                NarrationDelta() | TurnStarted() | ReadAloudRevealed() | Shown()
                | TableError() | TurnFinished()
            ):
                told.append(event)
        if isinstance(event, TurnFinished):
            finished = len(told)
    return told[:finished]


def begun(events: Iterable[TableEvent]) -> bool:
    """Whether any turn has started."""
    return any(isinstance(event, TurnStarted) for event in events)


def opening_failed(events: Iterable[TableEvent]) -> bool:
    """Whether the last turn was an opening that failed."""
    opening = failed = False
    for event in events:
        if isinstance(event, TurnStarted):
            opening, failed = event.action is None, False
        elif isinstance(event, TableError):
            failed = opening
    return failed
