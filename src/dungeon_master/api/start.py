"""What there is to play, starting it or opening a saved game, and leaving it."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, Request, status

from ..adventure.library import Offer, offer
from ..adventure.package import PackageRefused
from ..adventure.repository import UnknownContent
from ..events.contract import (
    AdventureChoice,
    SceneChoice,
    SessionResume,
    SessionStart,
    StartScreen,
)
from ..orchestration.table import SessionRunning, Table
from ..orchestration.turn import TurnInProgress
from ..saves import CannotContinue

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")


def _choice(offer: Offer) -> AdventureChoice:
    return AdventureChoice(
        id=offer.id,
        title=offer.title,
        from_beginning=offer.from_beginning,
        scenes=[SceneChoice(id=scene.id, name=scene.name) for scene in offer.scenes],
    )


def _table(request: Request) -> Table:
    return request.app.state.table


@contextmanager
def _refusals() -> Iterator[None]:
    """What a choice can be refused for, as HTTP answers."""
    try:
        yield
    except SessionRunning:
        raise HTTPException(status.HTTP_409_CONFLICT, "A session is running.") from None
    except TurnInProgress:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The dungeon master is still answering the last action."
        ) from None
    except (UnknownContent, PackageRefused, CannotContinue) as error:
        # Why is for the terminal: it can name what the group should not read.
        logger.warning("%s", error)
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "That cannot be played."
        ) from None


# Not async: it reads every package and saved game from disk, which must not hold up a stream.
@router.get("/start")
def start_screen(request: Request) -> StartScreen:
    """The saved games and the adventures to choose from, and the party entered last."""
    table = _table(request)
    opened = table.library.open_all()
    return StartScreen(
        games=table.games(opened),
        adventures=[_choice(offer(id, adventure)) for id, adventure in opened.items()],
        party=table.last_party,
    )


@router.post("/session", status_code=status.HTTP_204_NO_CONTENT)
async def start_session(request: Request, choice: SessionStart) -> None:
    """Start a new game. Its party and the opening arrive on the stream."""
    with _refusals():
        _table(request).start(choice)


@router.post("/session/resume", status_code=status.HTTP_204_NO_CONTENT)
async def resume_session(request: Request, choice: SessionResume) -> None:
    """Open a saved game, also from a running one. Its story and state arrive on the stream."""
    with _refusals():
        await _table(request).resume(choice.game)


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
async def end_session(request: Request) -> None:
    """End the running session, if any. Every page goes to the start screen."""
    await _table(request).end()
