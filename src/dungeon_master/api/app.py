"""The ASGI application: the API and, at the table, the built client.

At the table this is the one process the players' browser talks to
(ADR-0005). While developing, the Vite dev server serves the client instead
and proxies `/api` here, so a missing client build is not an error.
"""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..orchestration.agent import DungeonMaster
from ..orchestration.agent_sdk import AgentSdkDungeonMaster
from ..orchestration.credentials import CredentialSwitch
from ..orchestration.stand_in import StandInDungeonMaster
from ..orchestration.table import NoSessionRunning, Table
from ..saves.portraits import Portraits
from ..settings import Language, Settings
from . import game_master, portraits, session, start

logger = logging.getLogger(__name__)


class InsideRepository(Exception):
    """A journal, a saved game or a portrait would be written into the repository's working tree."""


def repository_root() -> Path | None:
    """The working tree this code runs from, or None when it is installed from a package."""
    return next((p for p in Path(__file__).resolve().parents if (p / ".git").exists()), None)


def check_outside(variable: str, directory: Path, repository: Path | None) -> Path:
    """The directory `variable` configures, resolved; refused when it lies inside `repository`.

    The journal and the saved games hold adventure text, and the portraits are
    the players' own: none of it enters the repository (ADR-0003, ADR-0010).
    `.gitignore` is the second defence, not the first.
    """
    resolved = directory.expanduser().resolve()
    if repository is not None and resolved.is_relative_to(repository.resolve()):
        raise InsideRepository(
            f"{variable}={directory} is inside the repository at {repository}. "
            "What is written there never enters it: choose a directory outside."
        )
    return resolved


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
    dungeon_master: Callable[[str], DungeonMaster] | None = None,
    *,
    settings: Settings | None = None,
    credentials: CredentialSwitch | None = None,
) -> FastAPI:
    """Build the application, with its one table. No session runs until the group starts one.

    Configuration comes from `Settings`: `DM_` environment variables or `.env`.
    `client_dist` is the directory of the built client, `DM_CLIENT_DIST` unless
    given. `dungeon_master` makes the dungeon master of a session from its
    system prompt: the Claude agent, or the stand-in with
    `DM_DUNGEON_MASTER=stand_in`; tests pass their own. `credentials` is the
    one switch the API and the dungeon masters share; pass it with a dungeon
    master that uses it.

    The session journals go to `DM_JOURNAL_DIR`, the saved games to
    `DM_SAVES_DIR` and the characters' portraits to `DM_PORTRAITS_DIR`; with one
    of them inside the repository's working tree, the application refuses to start.
    """
    settings = settings or Settings()
    repository = repository_root()
    journal_dir = check_outside("DM_JOURNAL_DIR", settings.journal_dir, repository)
    saves_dir = check_outside("DM_SAVES_DIR", settings.saves_dir, repository)
    portraits_dir = check_outside("DM_PORTRAITS_DIR", settings.portraits_dir, repository)
    client_dist = client_dist or settings.client_dist
    switch = credentials or CredentialSwitch(settings)

    def configured(system_prompt: str) -> DungeonMaster:
        if settings.dungeon_master == "stand_in":
            return StandInDungeonMaster()
        return AgentSdkDungeonMaster(settings, switch, system_prompt)

    table = Table(
        settings,
        switch,
        dungeon_master or configured,
        journal_dir=journal_dir,
        saves_dir=saves_dir,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        # uvicorn runs this only after every connection has closed, and a
        # browser never closes the table's stream: run it with
        # `--timeout-graceful-shutdown`, as the README does, or it waits forever.
        await table.close()

    app = FastAPI(title="AI Dungeon Master", lifespan=lifespan)
    app.state.table = table
    app.state.portraits = Portraits(portraits_dir)
    app.state.language = settings.language
    app.state.game_master_view = settings.game_master_view
    app.include_router(router)
    app.include_router(start.router)
    app.include_router(session.router)
    app.include_router(portraits.router)
    app.add_exception_handler(NoSessionRunning, session.no_session_running)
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
