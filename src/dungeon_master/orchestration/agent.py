"""The port behind which the dungeon master runs.

Model-dependent behaviour lives behind this interface so that everything above
and around it is testable without a model. The Claude Agent SDK adapter (#32)
implements it; tests use a scripted fake; until #32 the backend runs a
stand-in.
"""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from ..events.contract import DeclaredAction, ErrorCode
from ..events.story import StoryEvent
from ..settings import CredentialMode
from ..tools.toolbox import ToolBox


class DungeonMasterError(Exception):
    """A turn failed for a reason the table should be told about.

    `message` is written for the table and must never carry a credential; the
    turn runner publishes it as it is. Any other exception becomes the generic
    `agent_failed`.
    """

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code: ErrorCode = code
        self.message = message


@dataclass(frozen=True)
class TurnRecord:
    """What one model turn ran on and cost, for the journal. Never a credential.

    Its fields are the journal's `model_turn` fields of the same names.

    The model and the credential mode are known when the turn starts; the rest
    arrives with the SDK's result and stays None when the turn ends without
    one. `total_cost_usd` is as the SDK reports it, which for a resumed session
    was measured to be cumulative over the session, not per turn.
    """

    model: str
    credential_mode: CredentialMode
    agent_session_id: str | None = None
    total_cost_usd: float | None = None
    usage: dict[str, Any] | None = None
    model_usage: dict[str, Any] | None = None
    sdk_duration_ms: int | None = None
    sdk_is_error: bool | None = None


class DungeonMaster(Protocol):
    last_turn: TurnRecord | None
    """The last turn's record, once `take_turn` has run; None without a model."""

    def take_turn(
        self, action: DeclaredAction | None, tools: ToolBox, story: Sequence[StoryEvent]
    ) -> AsyncIterator[str]:
        """Answer one declared action, or open the scene when there is none.

        `story` is every finished turn before this one, for a dungeon master
        that does not remember them: the game may have been saved and continued.

        Yields the narration piece by piece, as it is written. Every change to
        durable state goes through `tools`, which tells the table about it.
        """
        ...
