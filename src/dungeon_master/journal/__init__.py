"""The session journal (ADR-0006): what happened in a session, in domain terms.

Written by the tool layer and by orchestration; the rules core only returns its
roll records. The format is described in docs/session-journal.md.
"""

from .journal import Journal, journal_file, utc_now
from .records import (
    JOURNAL_VERSION,
    Configuration,
    CredentialSwitched,
    DrawnTableRow,
    EncounterPlayed,
    JournalRecord,
    ModelTurn,
    Opponent,
    OpponentUpdated,
    PlanUpdated,
    QuestStarted,
    Revealed,
    Rolled,
    RowsDrawn,
    SceneStarted,
    SessionStarted,
    StateEvent,
    ToolCalled,
    journal_record_adapter,
)
from .scene import quest_started, scene_started

__all__ = [
    "JOURNAL_VERSION",
    "Configuration",
    "CredentialSwitched",
    "DrawnTableRow",
    "EncounterPlayed",
    "Journal",
    "JournalRecord",
    "ModelTurn",
    "Opponent",
    "OpponentUpdated",
    "PlanUpdated",
    "QuestStarted",
    "Revealed",
    "Rolled",
    "RowsDrawn",
    "SceneStarted",
    "SessionStarted",
    "StateEvent",
    "ToolCalled",
    "journal_file",
    "journal_record_adapter",
    "quest_started",
    "scene_started",
    "utc_now",
]
