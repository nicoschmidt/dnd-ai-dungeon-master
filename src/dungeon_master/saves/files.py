"""The files saved games are in: one each, in one directory.

They are ordinary files. A game is known by its file's name, so one copied
into the directory appears in the list as a game of its own.
"""

import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from .game import SAVE_VERSION, CannotContinue, SavedGame

SUFFIX = ".game.json"


class SavedGames:
    """`redact` is applied to every file, as to the journal: no credential is ever in one."""

    def __init__(self, directory: Path, redact: Callable[[str], str] = lambda text: text) -> None:
        self._directory = directory
        self._redact = redact

    def ids(self) -> list[str]:
        return sorted(p.name.removesuffix(SUFFIX) for p in self._directory.glob(f"*{SUFFIX}"))

    def written(self, id: str) -> datetime:
        """When the file was last written, for one that cannot say itself."""
        return datetime.fromtimestamp(self._path(id).stat().st_mtime, UTC)

    def read(self, id: str) -> SavedGame:
        """The game. Raises `CannotContinue` when there is none that this version can read."""
        if id not in self.ids():
            raise CannotContinue("unreadable", f"No saved game {id!r} in {self._directory}.")
        path = self._path(id)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if raw["version"] > SAVE_VERSION:
                raise CannotContinue(
                    "newer_version",
                    f"{path} has version {raw['version']}; this application reads {SAVE_VERSION}.",
                )
            return SavedGame.model_validate(raw)
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise CannotContinue("unreadable", f"{path} cannot be read: {error}") from None

    def write(self, id: str, game: SavedGame) -> None:
        """Replace the file in one step, so a crash leaves the old one as it was."""
        self._directory.mkdir(parents=True, exist_ok=True)
        path = self._path(id)
        beside = path.with_suffix(".tmp")
        beside.write_text(self._redact(game.model_dump_json(indent=1)) + "\n", encoding="utf-8")
        os.replace(beside, path)

    def _path(self, id: str) -> Path:
        return self._directory / f"{id}{SUFFIX}"
