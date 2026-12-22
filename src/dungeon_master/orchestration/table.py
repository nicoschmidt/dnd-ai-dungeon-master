"""The one table: the session it plays, or none, and what outlasts a session.

A session starts when the group has chosen what to play and entered who plays
it, and ends when the group leaves it. Between two sessions nothing is kept
but the party entered last: state, log, journal, prompt and agent session are
each session's own.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from pathlib import Path

from ..adventure.builtin import iteration_001_repository
from ..adventure.library import AdventureLibrary, playable
from ..adventure.models import Location
from ..adventure.repository import AdventureRepository, UnknownContent
from ..events.contract import SessionStart
from ..journal import Configuration
from ..session.party import Character, PartyEntry
from ..settings import CredentialMode, Language, Settings
from .agent import DungeonMaster
from .credentials import CredentialSwitch
from .prompt import fight_prompt, scene_prompt
from .session import TableSession


class NoSessionRunning(Exception):
    """What was asked for needs a running session."""


class SessionRunning(Exception):
    """A session is running: it is left before another one starts."""


@dataclass(frozen=True)
class Play:
    """What a session plays: the adventure, the scene's location if any, and the prompt."""

    adventure: AdventureRepository
    location: Location | None
    system_prompt: str


def open_play(
    library: AdventureLibrary, language: Language, adventure_id: str | None, scene: str | None
) -> Play:
    """The built-in fight, an adventure from its beginning, or a scene at one of its locations.

    Raises `UnknownContent` for an adventure or a scene that is not there to
    play, and `PackageRefused` for a package that does not validate.
    """
    if adventure_id is None:
        builtin = iteration_001_repository()
        return Play(builtin, None, fight_prompt(language, builtin))
    adventure = library.open(adventure_id)
    manifest = adventure.manifest()
    location = adventure.location(scene or manifest.start)
    if not playable(location):
        raise UnknownContent(f"Location {location.id!r} has neither an arrival nor areas.")
    introduction = () if scene else manifest.introduction
    return Play(adventure, location, scene_prompt(language, adventure, location, introduction))


class Table:
    """`dungeon_master` makes a new one for every session, from its system prompt."""

    def __init__(
        self,
        settings: Settings,
        credentials: CredentialSwitch,
        dungeon_master: Callable[[str], DungeonMaster],
        *,
        journal_dir: Path,
    ) -> None:
        self.library = AdventureLibrary(settings.adventures_dir)
        self.credentials = credentials
        self.session: TableSession | None = None
        self.last_party: PartyEntry | None = None
        self._settings = settings
        self._dungeon_master = dungeon_master
        self._journal_dir = journal_dir
        self._changed = asyncio.Event()
        self._closed = False

    def start(self, choice: SessionStart) -> None:
        """Start a session with what the group chose; its party starts the opening."""
        self.open(choice.adventure, choice.scene)
        self.enter_party(choice.party)

    def open(self, adventure: str | None = None, scene: str | None = None) -> TableSession:
        """A new session with nobody in it yet."""
        if self.session is not None:
            raise SessionRunning()
        play = open_play(self.library, self._settings.language, adventure, scene)
        self.session = TableSession(
            self._dungeon_master(play.system_prompt),
            adventure=play.adventure,
            location=play.location,
            redact=self.credentials.redact,
            journal_dir=self._journal_dir,
            configuration=Configuration(
                dungeon_master=self._settings.dungeon_master,
                model=self._settings.model,
                language=self._settings.language,
                credential_mode=self.credentials.mode,
                api_key_configured=self.credentials.api_key_configured,
            ),
        )
        self._wake()
        return self.session

    def running(self) -> TableSession:
        if self.session is None:
            raise NoSessionRunning()
        return self.session

    def enter_party(self, entry: PartyEntry) -> list[Character]:
        """Enter the party into the running session, and remember it for the next one."""
        party = self.running().enter_party(entry)
        self.last_party = entry
        return party

    def switch_credentials(self, mode: CredentialMode) -> None:
        """Switch what pays for the model, from the next turn on. A running session journals it."""
        self.credentials.switch(mode)
        if self.session is not None:
            self.session.credentials_switched(mode)

    async def end(self) -> None:
        """End the running session, if any, and every stream's subscription to it."""
        session, self.session = self.session, None
        self._wake()
        if session is not None:
            await session.close()

    async def close(self) -> None:
        """End every stream once it has caught up. Used at shutdown."""
        self._closed = True
        self._wake()
        if self.session is not None:
            await self.session.close()

    async def sessions(self) -> AsyncIterator[TableSession | None]:
        """The session running now, or none, then whatever follows it: what a stream follows."""
        while True:
            changed = self._changed
            yield self.session
            if self._closed:
                return
            await changed.wait()

    def _wake(self) -> None:
        self._changed.set()
        self._changed = asyncio.Event()
