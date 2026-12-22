"""One session at the table: its state, its event log, its tools and its turns."""

import random
import secrets
from collections.abc import Callable
from pathlib import Path

from ..adventure.builtin import iteration_001_repository
from ..adventure.models import Location
from ..adventure.repository import AdventureRepository
from ..events.contract import DeclaredAction, PartyUpdated
from ..events.log import EventLog
from ..journal import (
    Configuration,
    CredentialSwitched,
    Journal,
    SceneStarted,
    SessionStarted,
    StateEvent,
    journal_file,
    scene_started,
    utc_now,
)
from ..session.party import Character, PartyEntry, build_party
from ..settings import CredentialMode
from ..session.state import SessionState
from ..tools.toolbox import ToolBox
from .agent import DungeonMaster
from .credentials import CredentialSwitch
from .turn import TurnRunner


class PartyLocked(Exception):
    """The encounter has started: from now on only tools change the party."""


class PartyMissing(Exception):
    """Nobody has been entered yet, so nobody can act and there is no scene to open."""


class SceneOpened(Exception):
    """The scene is open, or opening: only an opening that failed is started again."""


class UnknownCharacter(Exception):
    """A declared action names a character the party does not have."""


class TableSession:
    """One table's session.

    `seed` seeds the dice the code rolls for the opponent, so a session's rolls
    can be reproduced; it is drawn at random unless given, and is the first
    thing the journal records. `adventure` is where opponents come from:
    iteration 001's built-in fight unless another is given. `location` is the
    scene a package plays, which the journal records next; there is none for
    the built-in fight.

    The journal goes to a file of its own in `journal_dir`, or, without one,
    stays in memory, as in tests. `configuration` is what the session runs
    with, for the journal; it never holds a credential.
    """

    def __init__(
        self,
        dungeon_master: DungeonMaster,
        *,
        adventure: AdventureRepository | None = None,
        location: Location | None = None,
        seed: int | None = None,
        redact: Callable[[str], str] = lambda text: text,
        journal_dir: Path | None = None,
        configuration: Configuration | None = None,
    ) -> None:
        self.seed = secrets.randbits(64) if seed is None else seed
        self.state = SessionState()
        self.events = EventLog()
        session_id = self.events.session_id
        self.journal = Journal(
            session_id,
            journal_file(journal_dir, session_id, utc_now()) if journal_dir else None,
            redact=redact,
        )
        self.journal.write(SessionStarted, seed=self.seed, configuration=configuration)
        if location is not None:
            self.journal.write(SceneStarted, **scene_started(location))
        self.tools = ToolBox(
            self.state,
            self.events.publish,
            adventure=adventure or iteration_001_repository(),
            dice=random.Random(self.seed),
            journal=self.journal,
        )
        self.turns = TurnRunner(
            dungeon_master, self.tools, self.events.publish, self.journal, redact
        )

    def enter_party(self, entry: PartyEntry) -> list[Character]:
        """Replace the party with what the group typed in, until the encounter starts.

        The players' action rather than the agent's, so it does not go through
        the tools; the table hears of it the same way, as `party_updated`.
        The first party starts the session's first turn, the opening.
        """
        if self.state.encounter is not None:
            raise PartyLocked()
        self.state.party = build_party(entry, self.state.party)
        event = PartyUpdated(party=[c.model_copy(deep=True) for c in self.state.party])
        self.journal.write(StateEvent, stream="table", event=event)
        self.events.publish(event)
        if self.state.party and not self.turns.started:
            self.turns.start(None)
        return self.state.party

    def open_scene(self) -> str:
        """Start the opening again after it failed. Returns the turn's id."""
        if not self.state.party:
            raise PartyMissing()
        if not self.turns.opening_failed:
            raise SceneOpened()
        return self.turns.start(None)

    def switch_credentials(self, credentials: CredentialSwitch, mode: CredentialMode) -> None:
        """Switch what pays for the model, from the next turn on, and journal it."""
        credentials.switch(mode)
        self.journal.write(CredentialSwitched, credential_mode=mode)

    def declare_action(self, action: DeclaredAction) -> str:
        """Start a turn. Returns its id."""
        if not self.state.party:
            raise PartyMissing()
        if action.character_id is not None and self.state.character(action.character_id) is None:
            raise UnknownCharacter(action.character_id)
        return self.turns.start(action)

    async def close(self) -> None:
        """Stop a running turn, end every open stream and close the journal."""
        await self.turns.cancel()
        self.events.close()
        self.journal.close()
