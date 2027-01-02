"""The one table: the session it plays, or none, and what outlasts a session.

A session starts when the group has chosen what to play and entered who plays
it, or a saved game to open, and ends when the group leaves it or opens another
game. Between two sessions only the saved games are kept, and the party entered
last: state, log, journal, prompt and agent session are each session's own.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from uuid import uuid4

from ..adventure.builtin import iteration_001_repository
from ..adventure.library import AdventureLibrary, quest_places, title, to_play
from ..adventure.models import Location
from ..adventure.package import PackageRefused
from ..adventure.paths import fights
from ..adventure.repository import AdventureRepository, UnknownContent
from ..events.contract import GameChoice, GamePlayed, SessionStart
from ..journal import Configuration, utc_now
from ..saves import (
    CannotContinue,
    Game,
    SavedGame,
    SavedGames,
    SavedState,
    name_of,
    own_save,
    restore,
)
from ..session.holding import Holding, of_adventure
from ..session.party import Character, PartyEntry
from ..settings import CredentialMode, Settings
from .agent import DungeonMaster
from .credentials import CredentialSwitch
from .prompt import system_prompt
from .session import PartyMissing, TableSession
from .turn import TurnInProgress

logger = logging.getLogger(__name__)

LONG_PROMPT = 100_000
"""The characters from which a system prompt with all places of a game is too long (ADR-0011)."""


class NoSessionRunning(Exception):
    """What was asked for needs a running session."""


class SessionRunning(Exception):
    """A session is running: it is left before another one starts."""


def scene_to_play(
    adventure: AdventureRepository, location_id: str, encounter: str | None = None
) -> Location:
    """The location, or `UnknownContent` when it is not there or holds nothing to play.

    So it is when the game begins with an `encounter` that is not one of the location's.
    """
    location = to_play(adventure, location_id)
    if encounter is not None and encounter not in [fight.path for fight in fights(location)]:
        raise UnknownContent(f"Location {location_id!r} has no encounter {encounter!r}.")
    return location


def holding_of(
    game: Game, adventure: AdventureRepository, state: SavedState | None = None
) -> Holding:
    """The places the game plays at, first the one it began at, and its quests.

    They follow from how it was started, and are worked out from the package each time
    (ADR-0011, point 1): a quest has where it is given and its targets, a scene has one place,
    the built-in fight none. A game that plays the adventure has what its `state` has opened so
    far (ADR-0012); there is none yet in a new game.
    Raises `UnknownContent` for a place that is not there, or holds nothing to play. What the
    adventure no longer has of a game that plays all of it is left out instead.
    """
    if game.location is None:
        return Holding()
    if game.whole_adventure:
        stands = state.quests if state else {}
        return of_adventure(adventure, game.location, state.location if state else None, stands)
    if game.quest is not None:
        quest = adventure.quest(game.quest)
        return Holding(quest_places(adventure, quest), (quest,))
    return Holding((scene_to_play(adventure, game.location),))


@dataclass(frozen=True)
class Continuable:
    """A saved game with what it needs: its adventure, its places and its quests."""

    saved: SavedGame
    adventure: AdventureRepository
    holding: Holding
    location: Location | None
    """The one of the places the party is at; none in the built-in fight."""


def continuable(
    saved: SavedGame, opened: Mapping[str, AdventureRepository | PackageRefused]
) -> Continuable:
    """Raises `CannotContinue` when the adventures do not have what the game needs."""
    id = saved.game.adventure
    adventure = iteration_001_repository() if id is None else opened.get(id)
    if adventure is None:
        raise CannotContinue("adventure_missing", f"No adventure {id!r}.")
    if isinstance(adventure, PackageRefused):
        raise CannotContinue("adventure_refused", str(adventure))
    if saved.game.quest is not None:
        try:
            adventure.quest(saved.game.quest)
        except UnknownContent as error:
            raise CannotContinue("quest_missing", str(error)) from None
    try:
        holding = holding_of(saved.game, adventure, saved.state)
    except UnknownContent as error:
        raise CannotContinue("scene_missing", str(error)) from None
    at = saved.state.location or saved.game.location
    location = next((place for place in holding.places if place.id == at), None)
    if at is not None and location is None:
        raise CannotContinue("scene_missing", f"Location {at!r} is not a place of this game.")
    if saved.game.whole_adventure and saved.game.location not in [p.id for p in holding.places]:
        logger.warning("Dropped the place the game began at: %r", saved.game.location)
    restore(saved.state, adventure)
    return Continuable(saved, adventure, holding, location)


def _quest_names(saved: SavedGame, found: AdventureRepository | PackageRefused | None) -> list[str]:
    """The quest the group chose, or else those the party has accepted and not completed.

    Only those the adventure still has.
    """
    if found is None or isinstance(found, PackageRefused):
        return []
    accepted = [id for id, state in saved.state.quests.items() if state == "accepted"]
    ids = [saved.game.quest] if saved.game.quest else accepted
    names = {quest.id: quest.name for quest in found.quests()}
    return [names[id] for id in ids if id in names]


class Table:
    """`dungeon_master` makes a new one for every session, from its system prompt."""

    def __init__(
        self,
        settings: Settings,
        credentials: CredentialSwitch,
        dungeon_master: Callable[[str], DungeonMaster],
        *,
        journal_dir: Path,
        saves_dir: Path,
    ) -> None:
        self.library = AdventureLibrary(settings.adventures_dir)
        self.saves = SavedGames(saves_dir, credentials.redact)
        self.credentials = credentials
        self.session: TableSession | None = None
        self.last_party: PartyEntry | None = None
        self._title: str | None = None
        self._settings = settings
        self._dungeon_master = dungeon_master
        self._journal_dir = journal_dir
        self._changed = asyncio.Event()
        self._closed = False

    @property
    def playing(self) -> GamePlayed | None:
        """What the running session plays, and where the party is. None without one."""
        if self.session is None:
            return None
        location = self.session.location
        return GamePlayed(
            adventure=self._title,
            scene=location.name if location else None,
        )

    def games(
        self, opened: Mapping[str, AdventureRepository | PackageRefused]
    ) -> list[GameChoice]:
        """The saved games, the last played first, each checked against the adventures."""
        games = [self._game(id, opened) for id in self.saves.ids()]
        return sorted(games, key=lambda game: game.last_played, reverse=True)

    def _game(
        self, id: str, opened: Mapping[str, AdventureRepository | PackageRefused]
    ) -> GameChoice:
        try:
            saved = self.saves.read(id)
        except CannotContinue as error:
            logger.warning("%s", error)
            return GameChoice(
                id=id,
                name=name_of(id),
                adventure=None,
                quests=[],
                scene=None,
                party=[],
                last_played=self.saves.written(id),
                problem=error.problem,
            )
        location, problem = None, None
        try:
            location = continuable(saved, opened).location
        except CannotContinue as error:
            logger.warning("Saved game %s cannot be continued: %s", id, error)
            problem = error.problem
        adventure = saved.game.adventure
        found = opened.get(adventure) if adventure else None
        return GameChoice(
            id=id,
            name=name_of(id),
            adventure=title(adventure, found) if adventure and found else adventure,
            quests=_quest_names(saved, found),
            scene=location.name if location else None,
            party=[character.name for character in saved.state.party],
            last_played=saved.last_played,
            problem=problem,
        )

    def start(self, choice: SessionStart) -> None:
        """Start a new game with what the group chose; its party starts the opening."""
        self.open(choice.adventure, choice.scene, choice.encounter, choice.quest)
        self.enter_party(choice.party)

    def open(
        self,
        adventure_id: str | None = None,
        scene: str | None = None,
        encounter: str | None = None,
        quest: str | None = None,
    ) -> TableSession:
        """A new game with nobody in it yet.

        An adventure without a scene and without a quest is played from its beginning, with all
        its quests.

        Raises `UnknownContent` for an adventure, a scene, an encounter or a quest that is
        not there to play, and `PackageRefused` for a package that does not validate.
        """
        if self.session is not None:
            raise SessionRunning()
        adventure, location = iteration_001_repository(), None
        from_beginning = scene is None
        if adventure_id is not None:
            adventure = self.library.open(adventure_id)
            start = adventure.manifest().start
            if quest is not None:
                location = quest_places(adventure, adventure.quest(quest))[0]
                from_beginning = location.id == start
            else:
                location = scene_to_play(adventure, scene or start, encounter)
        game = Game(
            id=uuid4().hex[:12],
            started=utc_now(),
            adventure=adventure_id,
            location=location.id if location else None,
            from_beginning=from_beginning,
            encounter=encounter,
            quest=quest,
            whole_adventure=adventure_id is not None and scene is None and quest is None,
        )
        return self._open(own_save(game.id), game, adventure, holding_of(game, adventure))

    async def resume(self, id: str) -> None:
        """Open a saved game in a new session, in the place of the running one, if any.

        A game's own save continues that game. One saved under a name starts a
        game of its own from there, so the named save stays as it is. Raises
        `CannotContinue`, and `TurnInProgress` while a turn is running: its end
        is what the running game is saved with.
        """
        ready = continuable(self.saves.read(id), self.library.open_all())
        saved = ready.saved
        if name_of(id) is not None:
            game = saved.game.model_copy(update={"id": uuid4().hex[:12], "started": utc_now()})
            saved = saved.model_copy(update={"game": game})
            id = own_save(game.id)
        left = self.session
        if left is not None and left.turns.busy:
            raise TurnInProgress()
        session = self._open(id, saved.game, ready.adventure, ready.holding, saved)
        # A game saved before its opening was over still has it to come.
        session.open_unless_begun()
        if left is not None:
            await left.close()

    def save_as(self, name: str, *, replace: bool) -> None:
        """Save the running game under a name, as it was after the last finished turn."""
        game = self.running().kept
        if game is None:
            raise PartyMissing()
        self.saves.write_as(name, game, replace=replace)

    def _open(
        self,
        file: str,
        game: Game,
        adventure: AdventureRepository,
        holding: Holding,
        resumed: SavedGame | None = None,
    ) -> TableSession:
        """The session of `game`, which saves itself as `file`. Takes the running one's place."""
        language = self._settings.language
        prompt = system_prompt(language, adventure, game, holding)
        if len(prompt) > LONG_PROMPT:
            logger.warning(
                "The system prompt has %d characters, more than %d: the places of this game are "
                "too large to tell the dungeon master all of them at once (ADR-0011).",
                len(prompt),
                LONG_PROMPT,
            )
        self.session = TableSession(
            self._dungeon_master(prompt),
            adventure=adventure,
            places=holding.places,
            redact=self.credentials.redact,
            journal_dir=self._journal_dir,
            configuration=Configuration(
                dungeon_master=self._settings.dungeon_master,
                model=self._settings.model,
                language=language,
                credential_mode=self.credentials.mode,
                api_key_configured=self.credentials.api_key_configured,
            ),
            game=game,
            save=partial(self.saves.write, file),
            resumed=resumed,
        )
        self._title = adventure.manifest().title if game.adventure else None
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
