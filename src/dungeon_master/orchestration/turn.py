"""One turn: a declared action in, or none for the opening; narration and state events out."""

import asyncio
import logging
import time
import traceback
from collections.abc import Callable
from dataclasses import asdict
from uuid import uuid4

from ..events.contract import (
    DeclaredAction,
    NarrationDelta,
    TableError,
    TableEvent,
    TurnFinished,
    TurnStarted,
)
from ..journal import Journal, ModelTurn
from ..tools.toolbox import ToolBox
from .agent import DungeonMaster, DungeonMasterError

logger = logging.getLogger(__name__)

AGENT_FAILED_MESSAGE = "The dungeon master could not finish this turn. Try again."


class TurnInProgress(Exception):
    """A turn is running. Interrupting it is deliberately not possible (ADR-0005)."""


class TurnRunner:
    """Runs one turn at a time and publishes what happens in it.

    Every `turn_started` is followed by a `turn_finished`, also when the
    dungeon master fails; the failure is an `error` event in between. Just
    before `turn_finished`, the turn is journaled: what the table was told,
    what the model cost, and the error, if there was one.

    A turn without a declared action is the opening: the dungeon master sets
    the scene before anyone has acted. It runs like any other turn.
    `started` says whether any turn has run yet, and `opening_failed` whether
    the last one was an opening that failed.
    """

    def __init__(
        self,
        dungeon_master: DungeonMaster,
        tools: ToolBox,
        publish: Callable[[TableEvent], object],
        journal: Journal,
        redact: Callable[[str], str] = lambda text: text,
    ) -> None:
        self._dungeon_master = dungeon_master
        self._tools = tools
        self._publish = publish
        self._journal = journal
        self._redact = redact
        self._task: asyncio.Task[None] | None = None
        self.started = False
        self.opening_failed = False

    @property
    def busy(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self, action: DeclaredAction | None) -> str:
        """Run a turn in the background, the opening without an action. Returns its id."""
        if self.busy:
            raise TurnInProgress()
        self.started = True
        self.opening_failed = False
        turn_id = uuid4().hex[:12]
        began = time.perf_counter()
        self._publish(TurnStarted(turn_id=turn_id, action=action))
        self._task = asyncio.create_task(self._run(turn_id, action, began))
        return turn_id

    async def wait(self) -> None:
        """Wait until the current turn, if any, has finished."""
        if self._task is not None:
            await asyncio.shield(self._task)

    async def cancel(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _run(self, turn_id: str, action: DeclaredAction | None, began: float) -> None:
        narration: list[str] = []
        error: TableError | None = None
        try:
            async for text in self._dungeon_master.take_turn(action, self._tools):
                if text:
                    narration.append(text)
                    self._publish(NarrationDelta(turn_id=turn_id, text=text))
        except DungeonMasterError as failure:
            logger.warning("turn %s failed: %s", turn_id, self._redact(failure.message))
            error = TableError(code=failure.code, message=failure.message, turn_id=turn_id)
            self._publish(error)
        except Exception:
            # The exception's text stays in the log, never in the event, and
            # passes through redaction first: it may carry a credential.
            logger.error("turn %s failed:\n%s", turn_id, self._redact(traceback.format_exc()))
            error = TableError(code="agent_failed", message=AGENT_FAILED_MESSAGE, turn_id=turn_id)
            self._publish(error)
        finally:
            self.opening_failed = action is None and error is not None
            self._journal_turn(turn_id, action, "".join(narration), error, began)
            self._publish(TurnFinished(turn_id=turn_id))

    def _journal_turn(
        self,
        turn_id: str,
        action: DeclaredAction | None,
        narration: str,
        error: TableError | None,
        began: float,
    ) -> None:
        # Without a model, as with the stand-in, there is nothing to say about one.
        record = self._dungeon_master.last_turn
        self._journal.write(
            ModelTurn,
            turn_id=turn_id,
            action=action,
            narration=narration,
            latency_ms=(time.perf_counter() - began) * 1000,
            error=error.code if error else None,
            **(asdict(record) if record else {}),
        )
