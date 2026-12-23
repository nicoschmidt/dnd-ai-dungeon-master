"""The files saved games are in: one each, in one directory.

The ones saved under a name are directly in it, every game's own save is in
`autosave/` below it. They are ordinary files, known by where they are: the id
is the path without the suffix, so one copied into the directory appears in the
list, and what the group typed as a name is the file's name.
"""

import json
import os
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from .game import SAVE_VERSION, CannotContinue, SavedGame

SUFFIX = ".game.json"
AUTOSAVE = "autosave"

NAME_BYTES = 200
"""The longest name: file systems take 255 bytes, the suffix included."""


class NotAName(Exception):
    """What the group typed cannot be the name of a file."""


class NameTaken(Exception):
    """A game is already saved under this name, and nobody has agreed to replace it."""


def own_save(game: str) -> str:
    """The id of the file a game saves itself in."""
    return f"{AUTOSAVE}/{game}"


def name_of(id: str) -> str | None:
    """The name a game was saved under, or None for a game's own save."""
    return None if id.startswith(f"{AUTOSAVE}/") else id


def _is_a_name(text: str) -> bool:
    """Whether a file can be called this, here and where the file is copied to."""
    return (
        text == text.strip()
        and text != ""
        and not text.startswith(".")
        and not re.search(r'[\x00-\x1f\x7f/\\:*?"<>|]', text)
        and len(text.encode()) <= NAME_BYTES
    )


class SavedGames:
    """`redact` is applied to every file, as to the journal: no credential is ever in one."""

    def __init__(self, directory: Path, redact: Callable[[str], str] = lambda text: text) -> None:
        self._directory = directory
        self._redact = redact

    def ids(self) -> list[str]:
        named = self._directory.glob(f"*{SUFFIX}")
        own = self._directory.glob(f"{AUTOSAVE}/*{SUFFIX}")
        return sorted(
            p.relative_to(self._directory).as_posix().removesuffix(SUFFIX) for p in (*named, *own)
        )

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

    def write_as(self, name: str, game: SavedGame, *, replace: bool) -> None:
        """Save under a name the group typed. Raises `NotAName` or `NameTaken`."""
        if not _is_a_name(name):
            raise NotAName(name)
        # Asked of the file system, which may not tell upper from lower case.
        if not replace and self._path(name).exists():
            raise NameTaken(name)
        self.write(name, game)

    def write(self, id: str, game: SavedGame) -> None:
        """Replace the file in one step, so a crash leaves the old one as it was."""
        path = self._path(id)
        path.parent.mkdir(parents=True, exist_ok=True)
        beside = path.with_suffix(".tmp")
        beside.write_text(self._redact(game.model_dump_json(indent=1)) + "\n", encoding="utf-8")
        os.replace(beside, path)

    def _path(self, id: str) -> Path:
        return self._directory / f"{id}{SUFFIX}"
