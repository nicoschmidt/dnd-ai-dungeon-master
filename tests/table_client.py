"""Talking to the app as the table's browser does, without a browser."""

from pathlib import Path
from typing import Any

import httpx2
from fastapi import FastAPI

from dungeon_master.api.app import create_app
from dungeon_master.orchestration.agent import DungeonMaster


def app_at_table(client_dist: Path, dungeon_master: DungeonMaster, **configured: Any) -> FastAPI:
    """The app with a session of the built-in fight running, and nobody in it yet.

    For a test about a running session; starting one is tests/test_start.py's.
    """
    app = create_app(client_dist, lambda system_prompt: dungeon_master, **configured)
    app.state.table.open()
    return app


def client(app: FastAPI) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://table")


def frames(body: str) -> list[dict[str, str]]:
    """Parse an SSE body into its frames, as an EventSource would see them."""
    parsed = []
    for block in body.strip().split("\n\n"):
        frame = {}
        for line in block.splitlines():
            if line.startswith(":"):
                continue
            name, _, value = line.partition(": ")
            frame[name] = value
        if frame:
            parsed.append(frame)
    return parsed
