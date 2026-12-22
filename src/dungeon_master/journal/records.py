"""The records of the session journal (ADR-0006): what happened, in domain terms.

Every record carries the same header — its sequence number in the session, when
it was written, the session's id, its type and the journal format's version —
and is one line of the session's JSON Lines file. The format is a contract of
its own: change it deliberately, bump `JOURNAL_VERSION` when an existing shape
changes (an addition does not), and describe the change in
docs/session-journal.md.

A record never carries a credential. The configuration in `SessionStarted` is a
closed list of fields for that reason, not a dump of the settings.
"""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from ..events.contract import DeclaredAction, EncounterUpdated, PartyUpdated, ReadAloudRevealed
from ..session.party import Condition
from ..settings import CredentialMode

JOURNAL_VERSION = 2

# In the serialisation schema, fields with defaults are always present, so the
# game master view's generated types do not make `type` optional.
_CONFIG = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class Record(BaseModel):
    """The header every record carries."""

    model_config = _CONFIG

    seq: int = Field(ge=1, description="The record's place in the session, from 1.")
    at: datetime = Field(description="When it was written, in UTC.")
    session_id: str
    version: int = JOURNAL_VERSION


class Configuration(BaseModel):
    """What the session runs with. Never a credential: only whether one is configured."""

    model_config = _CONFIG

    dungeon_master: str
    model: str
    language: str
    credential_mode: CredentialMode
    api_key_configured: bool


class SessionStarted(Record):
    type: Literal["session_started"] = "session_started"
    seed: int = Field(description="Seeds the dice the code rolls, so they can be reproduced.")
    configuration: Configuration | None = Field(
        default=None, description="None when the session runs without settings, as in tests."
    )


class ToolCalled(Record):
    """One call of one tool, whatever came of it."""

    type: Literal["tool_call"] = "tool_call"
    name: str
    arguments: dict[str, Any] = Field(description="As the model sent them, before checking.")
    ok: bool
    result: dict[str, Any] = Field(default_factory=dict, description="The data the model got back.")
    reason: str | None = Field(default=None, description="Why the tool refused.")
    events: list[str] = Field(
        default_factory=list,
        description="The types of the state events the call produced; each is a record of its own.",
    )
    duration_ms: float = Field(ge=0)


class Rolled(Record):
    """One roll the code made, complete enough to check it by hand."""

    type: Literal["roll"] = "roll"
    tool_call: int = Field(description="The `seq` of the tool call that rolled.")
    purpose: str
    expression: str
    dice: list[int]
    kept: list[int]
    modifier: int
    mode: str
    total: int


class Opponent(BaseModel):
    """One opponent as only the game master sees it."""

    model_config = _CONFIG

    id: str = Field(description="Unique in the encounter: ogre, or mill-rat-2 among several.")
    monster: str = Field(description="The monster's id in the adventure.")
    name: str
    armour_class: int
    current_hit_points: int
    max_hit_points: int
    conditions: list[Condition]
    attacks_this_turn: int
    initiative: int = Field(description="The initiative total its stat block rolled.")


class OpponentUpdated(BaseModel):
    """One opponent's state changed. Hidden: never on the table's stream."""

    model_config = _CONFIG

    type: Literal["opponent_updated"] = "opponent_updated"
    opponent: Opponent


StateChange = Annotated[
    PartyUpdated | EncounterUpdated | ReadAloudRevealed | OpponentUpdated,
    Field(discriminator="type"),
]


class StateEvent(Record):
    """A change of state, on whichever stream carries it.

    `table` events are the ones the table's stream sent. `game_master` events
    carry hidden state, such as the opponent's, which only the game master
    view shows.
    """

    type: Literal["state_event"] = "state_event"
    stream: Literal["table", "game_master"]
    event: StateChange = Field(description="The event as it was sent, or would be.")
    tool_call: int | None = Field(
        default=None,
        description="The `seq` of the tool call that caused it; None for the players' own.",
    )


class PlanUpdated(Record):
    """The dungeon master's plan, as it wrote it through a tool."""

    type: Literal["plan_update"] = "plan_update"
    tool_call: int = Field(description="The `seq` of the tool call that wrote it.")
    plan: str


class CredentialSwitched(Record):
    """The credential mode was switched; it takes effect at the next turn (ADR-0007)."""

    type: Literal["credential_switch"] = "credential_switch"
    credential_mode: CredentialMode


class ModelTurn(Record):
    """One declared action answered: what it cost, what ran it, and what it said."""

    type: Literal["model_turn"] = "model_turn"
    turn_id: str
    action: DeclaredAction = Field(description="The declared action as the player sent it.")
    narration: str = Field(description="Everything the table was told in this turn.")
    latency_ms: float = Field(ge=0, description="From the action's acceptance to the turn's end.")
    error: str | None = Field(default=None, description="The error code the table was sent.")
    model: str | None = Field(
        default=None, description="None without a model, as with the stand-in."
    )
    credential_mode: CredentialMode | None = None
    agent_session_id: str | None = Field(
        default=None, description="The SDK's session, resumed each turn."
    )
    total_cost_usd: float | None = Field(
        default=None,
        description="As the SDK reports it: for a resumed session, cumulative over the session.",
    )
    usage: dict[str, Any] | None = None
    model_usage: dict[str, Any] | None = None
    sdk_duration_ms: int | None = Field(default=None, description="The SDK's own measurement.")
    sdk_is_error: bool | None = Field(
        default=None, description="Whether the SDK's result was an error."
    )


JournalRecord = Annotated[
    SessionStarted
    | ToolCalled
    | Rolled
    | StateEvent
    | PlanUpdated
    | CredentialSwitched
    | ModelTurn,
    Field(discriminator="type"),
]
journal_record_adapter: TypeAdapter[JournalRecord] = TypeAdapter(JournalRecord)
