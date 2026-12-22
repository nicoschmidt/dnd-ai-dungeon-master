"""Saved games (ADR-0009): a snapshot of the whole game, one file each.

`game.py` is the format, and the way from a session's state into it and back;
`files.py` is the directory the files are in.
"""

from .files import SavedGames
from .game import SAVE_VERSION, CannotContinue, Game, SavedGame, SavedState, restore, snapshot

__all__ = [
    "SAVE_VERSION",
    "CannotContinue",
    "Game",
    "SavedGame",
    "SavedGames",
    "SavedState",
    "restore",
    "snapshot",
]
