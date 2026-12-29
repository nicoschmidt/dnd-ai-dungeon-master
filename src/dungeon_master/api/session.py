"""The table's routes: the event stream out; what the group does and the credential mode in.

Thin by intent (ADR-0005, commitment 4): each handler translates HTTP into one
call on the session and back.
"""

import logging
from collections.abc import AsyncIterable
from mimetypes import guess_type
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel

from ..events.contract import (
    Character,
    DeclaredAction,
    GamePlayed,
    NoSession,
    PartyEntry,
    SessionSave,
)
from ..orchestration.credentials import NoApiKey
from ..orchestration.session import (
    PartyLocked,
    PartyMissing,
    SceneOpened,
    UnknownCharacter,
)
from ..orchestration.table import NoSessionRunning, Table
from ..orchestration.turn import TurnInProgress
from ..saves import NameTaken, NotAName
from ..settings import CredentialMode

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/session")

NO_SESSION_ID = "none:0"
"""The id of `no_session`: of no session, so a page drops what an earlier one told it."""


class TurnAccepted(BaseModel):
    turn_id: str


class Credentials(BaseModel):
    """The credential mode in use. Never the credential itself (ADR-0007)."""

    mode: CredentialMode
    api_key_configured: bool


class CredentialChoice(BaseModel):
    mode: CredentialMode


def _table(request: Request) -> Table:
    return request.app.state.table


def no_session_running(request: Request, error: NoSessionRunning) -> JSONResponse:
    """The answer of every route that needs a running session, while there is none."""
    return JSONResponse({"detail": "No session is running."}, status.HTTP_409_CONFLICT)


def _no_party() -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, "Enter the party first.")


def _still_answering() -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT, "The dungeon master is still answering the last action."
    )


@router.get("/stream", response_class=EventSourceResponse)
async def stream(
    request: Request,
    last_event_id: Annotated[str | None, Header()] = None,
) -> AsyncIterable[ServerSentEvent]:
    """Every table event after `Last-Event-ID`, then each new one as it happens.

    Without `Last-Event-ID` — a fresh page — the whole session so far. When the
    session ends, or while there is none, `no_session`; then the next session.
    """
    async for session in _table(request).sessions():
        if session is None:
            event = NoSession()
            yield ServerSentEvent(event=event.type, id=NO_SESSION_ID, data=event)
            continue
        async for event_id, event in session.events.subscribe(last_event_id):
            yield ServerSentEvent(event=event.type, id=event_id, data=event)


@router.post("/actions", status_code=status.HTTP_202_ACCEPTED)
async def declare_action(request: Request, action: DeclaredAction) -> TurnAccepted:
    """Start a turn. Its narration and state changes arrive on the stream."""
    try:
        turn_id = _table(request).running().declare_action(action)
    except UnknownCharacter as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"No character {error.args[0]!r} in the party."
        ) from None
    except PartyMissing:
        raise _no_party() from None
    except TurnInProgress:
        raise _still_answering() from None
    return TurnAccepted(turn_id=turn_id)


@router.post("/opening", status_code=status.HTTP_202_ACCEPTED)
async def open_scene(request: Request) -> TurnAccepted:
    """Start the opening again after it failed. The first one starts with the session."""
    try:
        return TurnAccepted(turn_id=_table(request).running().open_scene())
    except PartyMissing:
        raise _no_party() from None
    except SceneOpened:
        raise HTTPException(status.HTTP_409_CONFLICT, "The scene has been opened.") from None


@router.put("/party")
async def enter_party(request: Request, entry: PartyEntry) -> list[Character]:
    """Replace the party, between two fights. The table hears of it on the stream."""
    try:
        return _table(request).enter_party(entry)
    except PartyLocked:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A fight is running. Only the dungeon master's tools change the party until it ends.",
        ) from None
    except TurnInProgress:
        raise _still_answering() from None


@router.get("/game")
async def game_played(request: Request) -> GamePlayed:
    """What is being played, for the name the page suggests to save it under."""
    table = _table(request)
    table.running()
    return table.playing


@router.get("/assets/{asset_id}")
def asset(request: Request, asset_id: str) -> Response:
    """An image the party has been shown (ADR-0003).

    One answer for every other: unknown, not shown yet or for the dungeon master
    alone, so that asking never tells what exists.
    """
    image = _table(request).running().image(asset_id)
    if image is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such image.")
    file, content = image
    return Response(content, media_type=guess_type(file)[0] or "application/octet-stream")


@router.post("/save", status_code=status.HTTP_204_NO_CONTENT)
async def save_as(request: Request, choice: SessionSave) -> None:
    """Save the game under a name, at any time: as it was after the last finished turn."""
    try:
        _table(request).save_as(choice.name, replace=choice.replace)
    except PartyMissing:
        raise _no_party() from None
    except NotAName:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "That cannot be the name of a file."
        ) from None
    except NameTaken:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A game is already saved under this name."
        ) from None
    except OSError as error:
        logger.error("The game could not be saved as %r: %s", choice.name, error)
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, "The game could not be saved."
        ) from None


def _credentials(request: Request) -> Credentials:
    switch = _table(request).credentials
    return Credentials(mode=switch.mode, api_key_configured=switch.api_key_configured)


@router.get("/credentials")
async def credentials(request: Request) -> Credentials:
    """Which credential the dungeon master runs on."""
    return _credentials(request)


@router.put("/credentials")
async def switch_credentials(request: Request, choice: CredentialChoice) -> Credentials:
    """Switch between the subscription and the API key. Takes effect at the next turn."""
    try:
        _table(request).switch_credentials(choice.mode)
    except NoApiKey as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    return _credentials(request)
