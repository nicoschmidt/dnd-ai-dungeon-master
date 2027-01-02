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

from ..events.contract import (
    DeclaredAction,
    EncounterUpdated,
    PartyUpdated,
    PeopleUpdated,
    QuestsUpdated,
    ReadAloudRevealed,
    Shown,
    SketchUpdated,
)
from ..rules.encounter import Outcome, Size
from ..session.party import Condition
from ..settings import CredentialMode

JOURNAL_VERSION = 5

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
    game: str | None = Field(
        default=None, description="The game's id: the same in every session that continues it."
    )
    resumed: bool = Field(
        default=False,
        description="Whether it continues a saved game. Its state then follows as records.",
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
    name: str = Field(description="As the table reads it, or what it really is while in disguise.")
    seen_as: str | None = Field(
        default=None, description="The name the table reads while it is in disguise."
    )
    size: Size | None = Field(
        default=None,
        description="Smaller than its stat block's once it has split. Not in a journal written "
        "before an opponent could.",
    )
    armour_class: int
    current_hit_points: int
    max_hit_points: int
    conditions: list[Condition]
    attacks_this_turn: int
    left: bool = Field(
        default=False,
        description="Out of the fight without being down: it fled, surrendered or was driven off.",
    )
    initiative: int = Field(description="The initiative total its stat block rolled.")


class OpponentUpdated(BaseModel):
    """One opponent's state changed. Hidden: never on the table's stream."""

    model_config = _CONFIG

    type: Literal["opponent_updated"] = "opponent_updated"
    opponent: Opponent


class Revealed(BaseModel):
    """Paths the party discovered, in the order revealed. Hidden: the table gets only the text.

    One per `reveal` call: a secret's path, then its `on_discovery` blocks', or the
    id of a handout or an image.
    """

    model_config = _CONFIG

    type: Literal["revealed"] = "revealed"
    paths: list[str] = Field(min_length=1)


class DrawnTableRow(BaseModel):
    """A row of a random table that has come up."""

    model_config = _CONFIG

    first: int = Field(description="The lowest result it covers.")
    last: int = Field(description="The highest result it covers.")
    text: list[str]
    true: bool | None = Field(description="Whether a rumour is true, where the adventure says so.")


class RowsDrawn(BaseModel):
    """What has come up on a table whose rows come up only once. Hidden: the table gets narration.

    Always all rows so far, in the order they came up.
    """

    model_config = _CONFIG

    type: Literal["rows_drawn"] = "rows_drawn"
    table: str = Field(description="The random table's id.")
    name: str
    rows: list[DrawnTableRow]
    left: int = Field(ge=0, description="How many rows have not come up yet.")


class EncounterPlayed(BaseModel):
    """An encounter of the adventure has ended. Hidden: the table does not get its path.

    Written again when it is played again and ends in another way.
    """

    model_config = _CONFIG

    type: Literal["encounter_played"] = "encounter_played"
    path: str
    outcome: Outcome


StateChange = Annotated[
    PartyUpdated
    | EncounterUpdated
    | PeopleUpdated
    | QuestsUpdated
    | SketchUpdated
    | ReadAloudRevealed
    | Shown
    | OpponentUpdated
    | Revealed
    | RowsDrawn
    | EncounterPlayed,
    Field(discriminator="type"),
]


class StateEvent(Record):
    """A change of state, on whichever stream carries it.

    `table` events are the ones the table's stream sent. `game_master` events
    carry hidden state, such as the opponents', what the party discovered, which
    encounters were played or which rows of a table have come up, which only the
    game master view shows.
    """

    type: Literal["state_event"] = "state_event"
    stream: Literal["table", "game_master"]
    event: StateChange = Field(description="The event as it was sent, or would be.")
    tool_call: int | None = Field(
        default=None,
        description="The `seq` of the tool call that caused it; None for the players' own, "
        "and for the state a resumed game starts with.",
    )


class SceneBlock(BaseModel):
    """A read-aloud block, with its text."""

    model_config = _CONFIG

    path: str
    when: list[str] = Field(description="When to read it, as the adventure says.")
    text: list[str] = Field(description="Its paragraphs.")


class SceneCheck(BaseModel):
    """How a secret is found: an ability check, a skill check, or a saving throw."""

    model_config = _CONFIG

    ability: str
    skill: str | None
    save: bool
    dc: int


class SceneSecret(BaseModel):
    model_config = _CONFIG

    path: str
    gm_notes: list[str]
    check: SceneCheck | None
    on_discovery: list[SceneBlock]


class SceneConnection(BaseModel):
    """A way to another area that a secret hides."""

    model_config = _CONFIG

    to: str = Field(description="The area's full path.")
    via: str | None
    direction: str | None
    secret: str = Field(description="The full path of the secret that hides it.")


class SceneEncounter(BaseModel):
    """An encounter of the location. Whether it was played is in `encounter_played`."""

    model_config = _CONFIG

    path: str
    trigger: list[str] = Field(description="When it starts, as the adventure says.")


_ENCOUNTERS = "Not in a journal written before played encounters were recorded."


class SceneArea(BaseModel):
    model_config = _CONFIG

    path: str
    label: str | None
    name: str
    read_aloud: list[SceneBlock]
    secrets: list[SceneSecret]
    connections: list[SceneConnection] = Field(
        description="Only the ways a secret hides: the others the party knows from the start."
    )
    encounters: list[SceneEncounter] = Field(default_factory=list, description=_ENCOUNTERS)


class SceneStarted(Record):
    """The scene a package plays, as far as it can be discovered (#119).

    Written right after `session_started`, when the session plays a location of
    a package, and again each time the party comes to another one: the last
    record says where it is. It carries adventure text: the journal stays out
    of the repository for that reason (ADR-0003).
    """

    type: Literal["scene_started"] = "scene_started"
    location: str = Field(description="The location's id.")
    name: str
    arrival: list[SceneBlock] = Field(description="The arrival's read-aloud blocks.")
    areas: list[SceneArea] = Field(description="In the package's order.")
    on_the_way: list[SceneEncounter] = Field(
        default_factory=list, description=f"The encounters on the way there. {_ENCOUNTERS}"
    )
    leaving: list[SceneEncounter] = Field(
        default_factory=list, description=f"The encounters when leaving. {_ENCOUNTERS}"
    )


class QuestStarted(Record):
    """A quest of the game, with what the table is not sent of it.

    Written at the start of the session for each, before the scene, whether or not the party
    has accepted it: how it stands is in the `quests_updated` events. Written during the
    session for one that has become available, after the call that completed another.
    """

    type: Literal["quest_started"] = "quest_started"
    quest: str = Field(description="The quest's id.")
    name: str
    objective: list[str]
    reward: list[str]
    gm_notes: list[str]


class PlanUpdated(Record):
    """The dungeon master's plan, as it wrote it through a tool."""

    type: Literal["plan_update"] = "plan_update"
    tool_call: int | None = Field(
        description="The `seq` of the tool call that wrote it; None for the plan a resumed "
        "game starts with."
    )
    plan: str


class CredentialSwitched(Record):
    """The credential mode was switched; it takes effect at the next turn (ADR-0007)."""

    type: Literal["credential_switch"] = "credential_switch"
    credential_mode: CredentialMode


class ModelTurn(Record):
    """One turn of the dungeon master: what it cost, what ran it, and what it said."""

    type: Literal["model_turn"] = "model_turn"
    turn_id: str
    action: DeclaredAction | None = Field(
        description="The declared action as the player sent it; null when the turn is the opening."
    )
    narration: str = Field(description="Everything the table was told in this turn.")
    latency_ms: float = Field(ge=0, description="From the turn's start to its end.")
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
    | QuestStarted
    | SceneStarted
    | ToolCalled
    | Rolled
    | StateEvent
    | PlanUpdated
    | CredentialSwitched
    | ModelTurn,
    Field(discriminator="type"),
]
journal_record_adapter: TypeAdapter[JournalRecord] = TypeAdapter(JournalRecord)
