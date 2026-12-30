"""One session at the table: its state, its event log, its tools and its turns."""

import logging
import random
import secrets
from collections.abc import Callable, Sequence
from pathlib import Path
from uuid import uuid4

from ..adventure.builtin import iteration_001_repository
from ..adventure.models import Location
from ..adventure.repository import AdventureRepository
from ..adventure.showing import portrait_of, shown_images
from ..events.contract import DeclaredAction, NotSaved, PartyUpdated, TableEvent
from ..events.log import EventLog
from ..events.story import begun, opening_failed, story, with_speakers
from ..journal import (
    Configuration,
    CredentialSwitched,
    Journal,
    QuestStarted,
    SceneStarted,
    SessionStarted,
    StateEvent,
    journal_file,
    scene_started,
    utc_now,
)
from ..saves import Game, SavedGame, restore, snapshot
from ..session.party import Character, PartyEntry, build_party
from ..settings import CredentialMode
from ..session.state import SessionState
from ..tools.toolbox import ToolBox
from .agent import DungeonMaster
from .turn import TurnInProgress, TurnRunner

logger = logging.getLogger(__name__)


class PartyLocked(Exception):
    """A fight is running: until it has an outcome, only tools change the party."""


class PartyMissing(Exception):
    """Nobody has been entered yet, so nobody can act and there is no scene to open."""


class SceneOpened(Exception):
    """The scene is open, or opening: only an opening that failed is started again."""


class UnknownCharacter(Exception):
    """A declared action names a character the party does not have."""


class TableSession:
    """One table's session: a new game, or a saved one continued.

    `seed` seeds the dice the code rolls for the opponent, so a session's rolls
    can be reproduced; it is drawn at random unless given, and is the first
    thing the journal records. `adventure` is where opponents come from:
    iteration 001's built-in fight unless another is given. `places` are the
    locations of a package the game plays at, first the one it began at; there
    are none for the built-in fight. The journal records next the quest of the
    game, if it plays one, and the place the party is at.

    The journal goes to a file of its own in `journal_dir`, or, without one,
    stays in memory, as in tests. `configuration` is what the session runs
    with, for the journal; it never holds a credential.

    `game` is the game this session plays, and `save` keeps it: after every
    finished turn and every change of the party, or never without one, as in
    tests. `resumed` is the saved game to go on from: its story and state come
    first on both streams, and the opening runs only if it never has.

    `kept` is the game as it was last saved: after the last finished turn.
    """

    def __init__(
        self,
        dungeon_master: DungeonMaster,
        *,
        adventure: AdventureRepository | None = None,
        places: Sequence[Location] = (),
        seed: int | None = None,
        redact: Callable[[str], str] = lambda text: text,
        journal_dir: Path | None = None,
        configuration: Configuration | None = None,
        game: Game | None = None,
        save: Callable[[SavedGame], None] | None = None,
        resumed: SavedGame | None = None,
    ) -> None:
        adventure = self._adventure = adventure or iteration_001_repository()
        self.seed = secrets.randbits(64) if seed is None else seed
        self.game = game or Game(
            id=uuid4().hex[:12],
            started=utc_now(),
            adventure=None,
            location=places[0].id if places else None,
            from_beginning=False,
        )
        self.state = restore(resumed.state, adventure) if resumed else SessionState()
        # A new game, or one saved before the party could travel, is where it began.
        self.state.location = self.state.location or self.game.location
        self.events: EventLog[TableEvent] = EventLog()
        self._save = save
        self.kept: SavedGame | None = resumed
        session_id = self.events.session_id
        self.journal = Journal(
            session_id,
            journal_file(journal_dir, session_id, utc_now()) if journal_dir else None,
            redact=redact,
        )
        self.journal.write(
            SessionStarted,
            seed=self.seed,
            configuration=configuration,
            game=self.game.id,
            resumed=resumed is not None,
        )
        quests = [adventure.quest(self.game.quest)] if self.game.quest else []
        self.tools = ToolBox(
            self.state,
            self.events.publish,
            adventure=adventure,
            dice=random.Random(self.seed),
            journal=self.journal,
            places=places,
            quests=quests,
        )
        for quest in quests:
            self.journal.write(
                QuestStarted,
                quest=quest.id,
                name=quest.name,
                objective=list(quest.objective),
                reward=list(quest.reward),
                gm_notes=list(quest.gm_notes),
            )
        if (location := self.location) is not None:
            self.journal.write(SceneStarted, **scene_started(location))
        self.turns = TurnRunner(
            dungeon_master, self.tools, self.events, self.journal, redact, finished=self.save
        )
        if resumed:
            names = {c.id: c.name for c in self.state.party}
            for event in with_speakers(resumed.story, names):
                self.events.publish(event)
            self.tools.restate()

    @property
    def location(self) -> Location | None:
        """Where the party is. None in the built-in fight."""
        location, _ = self.tools.whereabouts()
        return location

    def enter_party(self, entry: PartyEntry) -> list[Character]:
        """Replace the party with what the group typed in, between two fights and two turns.

        The players' action rather than the agent's, so it does not go through
        the tools; the table hears of it the same way, as `party_updated`.
        The first party starts the session's first turn, the opening.

        Raises `PartyLocked` while a fight is running, and `TurnInProgress` during a turn:
        what the group typed in would undo what a tool has changed meanwhile.
        """
        encounter = self.state.encounter
        if encounter is not None and encounter.outcome is None:
            raise PartyLocked()
        if self.turns.busy:
            raise TurnInProgress()
        self.state.party = build_party(entry, self.state.party)
        event = PartyUpdated(party=[c.model_copy(deep=True) for c in self.state.party])
        self.journal.write(StateEvent, stream="table", event=event)
        self.events.publish(event)
        self.save()
        self.open_unless_begun()
        return self.state.party

    def open_unless_begun(self) -> None:
        """Start the opening, unless a turn has ever started or nobody is there."""
        if self.state.party and not begun(self.events.events):
            self.turns.start(None)

    def open_scene(self) -> str:
        """Start the opening again after it failed. Returns the turn's id."""
        if not self.state.party:
            raise PartyMissing()
        if not opening_failed(self.events.events):
            raise SceneOpened()
        return self.turns.start(None)

    def save(self) -> None:
        """Save the game as it stands between two turns. Failing to does not end it."""
        self.kept = SavedGame(
            game=self.game,
            last_played=utc_now(),
            state=snapshot(self.state),
            story=story(self.events.events),
        )
        if self._save is None:
            return
        try:
            self._save(self.kept)
        except OSError as error:
            logger.error("The game could not be saved: %s", error)
            self.events.publish(NotSaved())

    def image(self, asset_id: str) -> tuple[str, bytes] | None:
        """The name of the image's file and the image, once the table may see it.

        What was shown, the portraits of the current or last fight's opponents,
        and those of the people the party has met.
        """
        adventure = self._adventure
        met = [o.seen_as or o.monster for o in self.state.opponents]
        met += [adventure.npc(person.id) for person in self.state.people]
        seen = shown_images(adventure, self.state.revealed)
        if asset_id not in seen | {portrait_of(adventure, who) for who in met}:
            return None
        with adventure.open_asset(asset_id) as image:
            return adventure.asset(asset_id).file, image.read()

    def credentials_switched(self, mode: CredentialMode) -> None:
        """Journal what pays for the model from the next turn on."""
        self.journal.write(CredentialSwitched, credential_mode=mode)

    def declare_action(self, action: DeclaredAction) -> str:
        """Start a turn. Returns its id."""
        if not self.state.party:
            raise PartyMissing()
        if action.character_id is None:
            return self.turns.start(action)
        character = self.state.character(action.character_id)
        if character is None:
            raise UnknownCharacter(action.character_id)
        return self.turns.start(action, speaker=character.name)

    async def close(self) -> None:
        """Stop a running turn, end every open stream and close the journal."""
        await self.turns.cancel()
        self.events.close()
        self.journal.close()
