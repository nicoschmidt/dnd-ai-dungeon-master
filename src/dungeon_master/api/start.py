"""The start screen's routes: what there is to play, starting a session, and leaving it."""

import logging

from fastapi import APIRouter, HTTPException, Request, status

from ..adventure.library import Offer
from ..adventure.package import PackageRefused
from ..adventure.repository import UnknownContent
from ..events.contract import AdventureChoice, SceneChoice, SessionStart, StartScreen
from ..orchestration.table import SessionRunning, Table

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")


def _choice(offer: Offer) -> AdventureChoice:
    return AdventureChoice(
        id=offer.id,
        title=offer.title,
        from_beginning=offer.from_beginning,
        scenes=[SceneChoice(id=scene.id, name=scene.name) for scene in offer.scenes],
    )


# Not async: it reads every package from disk, which must not hold up a stream.
@router.get("/start")
def start_screen(request: Request) -> StartScreen:
    """The adventures to choose from, and the party entered last."""
    table: Table = request.app.state.table
    return StartScreen(
        adventures=[_choice(offer) for offer in table.library.offers()], party=table.last_party
    )


@router.post("/session", status_code=status.HTTP_204_NO_CONTENT)
async def start_session(request: Request, choice: SessionStart) -> None:
    """Start a session. Its party and the opening arrive on the stream."""
    table: Table = request.app.state.table
    try:
        table.start(choice)
    except SessionRunning:
        raise HTTPException(status.HTTP_409_CONFLICT, "A session is running.") from None
    except (UnknownContent, PackageRefused) as error:
        # Why is for the terminal: it can name what the group should not read.
        logger.warning("%s", error)
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "That cannot be played."
        ) from None


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
async def end_session(request: Request) -> None:
    """End the running session, if any. Every page goes to the start screen."""
    table: Table = request.app.state.table
    await table.end()
