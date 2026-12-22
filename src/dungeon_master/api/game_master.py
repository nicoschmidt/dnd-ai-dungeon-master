"""The game master's routes: whether the view is on, and its stream of journal records.

The game master's stream is the session journal as it is written (ADR-0006):
every record since the session started, then each new one. The view renders
from these records and from nothing else. Nothing on this stream ever reaches
the table's, which has its own, closed list of event types.

`DM_GAME_MASTER_VIEW=false` turns the stream off; the journal is still
written to its file.
"""

from collections.abc import AsyncIterable
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel

from ..orchestration.table import Table

router = APIRouter(prefix="/api/gm")


class GameMasterView(BaseModel):
    enabled: bool


def _enabled(request: Request) -> bool:
    return request.app.state.game_master_view


def _require_enabled(request: Request) -> None:
    if not _enabled(request):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "The game master view is switched off (DM_GAME_MASTER_VIEW).",
        )


@router.get("/view")
async def view(request: Request) -> GameMasterView:
    """Whether the game master's stream runs. The view asks before it connects."""
    return GameMasterView(enabled=_enabled(request))


@router.get(
    "/stream", response_class=EventSourceResponse, dependencies=[Depends(_require_enabled)]
)
async def stream(
    request: Request,
    last_event_id: Annotated[str | None, Header()] = None,
) -> AsyncIterable[ServerSentEvent]:
    """Every journal record after `Last-Event-ID`, then each new one as it is written.

    Without `Last-Event-ID` — a fresh page — the whole session so far, from
    which the view builds the current state. It then follows into the next
    session; between two, it says nothing and the view keeps the last one.
    """
    table: Table = request.app.state.table
    async for session in table.sessions():
        if session is None:
            continue
        async for event_id, record in session.journal.subscribe(last_event_id):
            yield ServerSentEvent(event=record.type, id=event_id, data=record)
