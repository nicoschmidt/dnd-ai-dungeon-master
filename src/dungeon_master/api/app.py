"""The ASGI application: the API and, at the table, the built client.

At the table this is the one process the players' browser talks to
(ADR-0005). While developing, the Vite dev server serves the client instead
and proxies `/api` here, so a missing client build is not an error.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..adventure.builtin import iteration_001_repository
from ..adventure.filesystem import FileSystemAdventureRepository
from ..adventure.models import Location
from ..adventure.repository import AdventureRepository
from ..journal import Configuration
from ..orchestration.agent import DungeonMaster
from ..orchestration.agent_sdk import AgentSdkDungeonMaster
from ..orchestration.credentials import CredentialSwitch
from ..orchestration.prompt import fight_prompt, scene_prompt
from ..orchestration.session import TableSession
from ..orchestration.stand_in import StandInDungeonMaster
from ..settings import Language, Settings
from . import game_master, session

logger = logging.getLogger(__name__)


class JournalInsideRepository(Exception):
    """The journal would be written into the repository's working tree (ADR-0006)."""


def repository_root() -> Path | None:
    """The working tree this code runs from, or None when it is installed from a package."""
    return next((p for p in Path(__file__).resolve().parents if (p / ".git").exists()), None)


def check_journal_dir(journal_dir: Path, repository: Path | None) -> Path:
    """The journal's directory, resolved; refused when it lies inside `repository`.

    The journal holds adventure text, which never enters the repository
    (ADR-0003). `.gitignore` is the second defence, not the first.
    """
    resolved = journal_dir.expanduser().resolve()
    if repository is not None and resolved.is_relative_to(repository.resolve()):
        raise JournalInsideRepository(
            f"DM_JOURNAL_DIR={journal_dir} is inside the repository at {repository}. "
            "The journal holds adventure text: choose a directory outside it."
        )
    return resolved


@dataclass(frozen=True)
class Play:
    """What the table plays: the adventure, the scene's location if any, and the prompt."""

    adventure: AdventureRepository
    location: Location | None
    system_prompt: str


def open_adventure(settings: Settings) -> Play:
    """What the table plays, and the dungeon master's system prompt for it.

    Without `DM_ADVENTURE_DIR`, iteration 001's built-in fight, with no
    location. With it, a scene at `DM_LOCATION`, or at the manifest's `start`. A package that does not
    validate raises `PackageRefused` naming every finding, and an unknown
    location `UnknownContent` naming the known ones, so the backend does not
    start on them.
    """
    if settings.adventure_dir is None:
        builtin = iteration_001_repository()
        return Play(builtin, None, fight_prompt(settings.language, builtin))
    adventure = FileSystemAdventureRepository(settings.adventure_dir)
    location = adventure.location(settings.location or adventure.manifest().start)
    return Play(adventure, location, scene_prompt(settings.language, adventure, location))


class Health(BaseModel):
    status: str


class TableLanguage(BaseModel):
    language: Language


router = APIRouter(prefix="/api")


@router.get("/health")
def health() -> Health:
    return Health(status="ok")


@router.get("/language")
def language(request: Request) -> TableLanguage:
    """The table's language, `DM_LANGUAGE`. The client reads it before it renders anything."""
    return TableLanguage(language=request.app.state.language)


def create_app(
    client_dist: Path | None = None,
    dungeon_master: DungeonMaster | None = None,
    *,
    settings: Settings | None = None,
    credentials: CredentialSwitch | None = None,
) -> FastAPI:
    """Build the application, with one session for the one table.

    Configuration comes from `Settings`: `DM_` environment variables or `.env`.
    `client_dist` is the directory of the built client, `DM_CLIENT_DIST` unless
    given. The dungeon master is the Claude agent, or the stand-in with
    `DM_DUNGEON_MASTER=stand_in`; tests pass their own. What is played comes
    from `open_adventure`. `credentials` is the one switch the API and the
    dungeon master share; pass it with a dungeon master that uses it.

    The session journal goes to `DM_JOURNAL_DIR`; with a directory inside the
    repository's working tree, the application refuses to start.
    """
    settings = settings or Settings()
    journal_dir = check_journal_dir(settings.journal_dir, repository_root())
    client_dist = client_dist or settings.client_dist
    play = open_adventure(settings)
    credentials = credentials or CredentialSwitch(settings)
    if dungeon_master is None:
        dungeon_master = (
            AgentSdkDungeonMaster(settings, credentials, play.system_prompt)
            if settings.dungeon_master == "agent"
            else StandInDungeonMaster()
        )

    table = TableSession(
        dungeon_master,
        adventure=play.adventure,
        location=play.location,
        redact=credentials.redact,
        journal_dir=journal_dir,
        configuration=Configuration(
            dungeon_master=settings.dungeon_master,
            model=settings.model,
            language=settings.language,
            credential_mode=credentials.mode,
            api_key_configured=credentials.api_key_configured,
        ),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        # uvicorn runs this only after every connection has closed, and a
        # browser never closes the table's stream: run it with
        # `--timeout-graceful-shutdown`, as the README does, or it waits forever.
        await table.close()

    app = FastAPI(title="AI Dungeon Master", lifespan=lifespan)
    app.state.session = table
    app.state.credentials = credentials
    app.state.language = settings.language
    app.state.game_master_view = settings.game_master_view
    app.include_router(router)
    app.include_router(session.router)
    app.include_router(game_master.router)

    # Mounted last: a mount at "/" would otherwise shadow the API routes.
    if client_dist.is_dir():
        index = client_dist / "index.html"

        # The game master view is a route of the same client: the page decides
        # by its path what to render.
        @app.get("/gm", include_in_schema=False)
        def game_master_view() -> FileResponse:
            return FileResponse(index)

        app.mount("/", StaticFiles(directory=client_dist, html=True), name="client")
    else:
        logger.warning(
            "No client build at %s; serving the API only. "
            "Run `npm run build` in client/ to play at the table.",
            client_dist.resolve(),
        )

    return app


app = create_app()
