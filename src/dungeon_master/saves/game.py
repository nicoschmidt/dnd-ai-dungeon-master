"""The saved game's format: what is played, the session's state, and the story.

It names content of the adventure by id and copies none of it, so a corrected
package reaches a game that is already running. It holds no settings: those
are the ones of the evening the game is continued.

The format is versioned (docs/saved-games.md). A new field gets a default that
says what it means for a game saved before it existed, and leaves
`SAVE_VERSION` alone. A changed shape raises it, and comes with the code that
lifts an older game.
"""

import logging
from collections.abc import Callable
from datetime import datetime
from functools import partial

from pydantic import BaseModel, ConfigDict, Field

from ..adventure.paths import Nested
from ..adventure.repository import AdventureRepository, UnknownContent
from ..adventure.showing import revealed_item
from ..events.contract import GameProblem
from ..events.story import StoryEvent
from ..rules.dice import RollRecord
from ..rules.encounter import Outcome, Size
from ..rules.initiative import InitiativeEntry
from ..session.party import Character, Condition
from ..session.state import (
    Acquaintance,
    DrawnRow,
    Encounter,
    OpponentState,
    QuestState,
    SessionState,
)

logger = logging.getLogger(__name__)

SAVE_VERSION = 1


class CannotContinue(Exception):
    """A saved game that cannot be continued, and why. The message is for the terminal."""

    def __init__(self, problem: GameProblem, message: str) -> None:
        super().__init__(message)
        self.problem: GameProblem = problem


class Game(BaseModel):
    """Which game it is, and what is played. The same in every session that continues it."""

    model_config = ConfigDict(frozen=True)

    id: str
    started: datetime
    adventure: str | None = Field(description="None is the built-in fight.")
    location: str | None = Field(description="Where it began. None in the built-in fight.")
    from_beginning: bool = Field(description="Whether the adventure's introduction belongs to it.")
    encounter: str | None = Field(default=None, description="The path of the fight it began with.")
    quest: str | None = Field(
        default=None,
        description="The id of the quest it plays, if the group chose one. None in a game saved "
        "before a quest could be played.",
    )
    whole_adventure: bool = Field(
        default=False,
        description="Whether it plays the adventure, with every quest of the package that can be "
        "played (ADR-0012). It then has no single quest. False in a game saved before that could "
        "be played: it plays its quest, its scene or its fight.",
    )


class SavedOpponent(BaseModel):
    """An opponent, with its monster's id in the place of the stat block."""

    id: str
    name: str
    monster: str
    current_hit_points: int
    initiative: RollRecord
    conditions: list[Condition]
    attacks_this_turn: int
    left: bool = Field(
        default=False, description="False in a fight saved before an opponent could leave one."
    )
    person: str | None = Field(
        default=None, description="Not known in a fight saved before opponents could be people."
    )
    seen_as: str | None = Field(
        default=None,
        description="The id of the monster it looks like, while it is in disguise. None in a "
        "fight saved before an opponent could be.",
    )
    size: Size | None = Field(
        default=None,
        description="None in a fight saved before an opponent could split: it then has the size "
        "of its stat block.",
    )


class SavedRow(BaseModel):
    """A row of a table that has come up, by the table's id and the first result it covers."""

    table: str
    result: int


class SavedState(BaseModel):
    """`SessionState`, field by field."""

    party: list[Character]
    encounter: Encounter | None
    opponents: list[SavedOpponent]
    initiative: dict[str, InitiativeEntry]
    plan: str | None
    revealed: list[str]
    people: list[Acquaintance] = Field(
        default_factory=list, description="None in a game saved before anyone could be introduced."
    )
    entered: list[str] = Field(
        default_factory=list, description="None in a game saved before areas were recorded."
    )
    location: str | None = Field(
        default=None,
        description="Where the party is. None in the built-in fight, and in a game saved before "
        "the party could travel: it is where the game began.",
    )
    area: str | None = None
    quests: dict[str, QuestState] = Field(
        default_factory=dict,
        description="How each quest stands that the party has accepted, by its id. Empty until "
        "it has, and in a game without one.",
    )
    drawn: list[SavedRow] = Field(
        default_factory=list, description="None in a game saved before tables were rolled on."
    )
    fight: str | None = Field(
        default=None,
        description="The path of the adventure's encounter that is running. Not known in a fight "
        "saved before played encounters were recorded: it then leaves nothing when it ends.",
    )
    played: dict[str, Outcome] = Field(
        default_factory=dict,
        description="How the adventure's encounters ended, by path. None in a game saved before "
        "they were recorded.",
    )


class SavedGame(BaseModel):
    version: int = SAVE_VERSION
    game: Game
    last_played: datetime
    state: SavedState
    story: list[StoryEvent]


def snapshot(state: SessionState) -> SavedState:
    return SavedState(
        party=state.party,
        encounter=state.encounter,
        opponents=[
            SavedOpponent(
                id=o.id,
                name=o.name,
                monster=o.monster.id,
                current_hit_points=o.current_hit_points,
                initiative=o.initiative,
                conditions=o.conditions,
                attacks_this_turn=o.attacks_this_turn,
                left=o.left,
                person=o.person,
                seen_as=o.seen_as.id if o.seen_as else None,
                size=o.size,
            )
            for o in state.opponents
        ],
        initiative=state.initiative,
        plan=state.plan,
        revealed=state.revealed,
        people=state.people,
        entered=state.entered,
        location=state.location,
        area=state.area,
        quests=state.quests,
        drawn=[SavedRow(table=d.table.id, result=d.row.range[0]) for d in state.drawn],
        fight=state.fight,
        played=state.played,
    ).model_copy(deep=True)


def restore(saved: SavedState, adventure: AdventureRepository) -> SessionState:
    """The session's state, with its content looked up in the adventure as it is now.

    What the adventure no longer has is dropped with a warning, except a
    monster of a running fight: without it, the game cannot go on.
    """
    saved = saved.model_copy(deep=True)
    fighting = saved.encounter is not None and saved.encounter.outcome is None
    opponents = []
    for opponent in saved.opponents:
        try:
            monster = adventure.monster(opponent.monster)
            seen_as = adventure.monster(opponent.seen_as) if opponent.seen_as else None
        except UnknownContent as error:
            if fighting:
                raise CannotContinue("monster_missing", str(error)) from None
            logger.warning("Dropped an opponent of a fight that is over: %s", error)
            continue
        opponents.append(
            OpponentState(
                id=opponent.id,
                name=opponent.name,
                monster=monster,
                size=opponent.size or monster.size,
                current_hit_points=opponent.current_hit_points,
                initiative=opponent.initiative,
                conditions=opponent.conditions,
                attacks_this_turn=opponent.attacks_this_turn,
                left=opponent.left,
                person=(
                    opponent.person
                    if opponent.person and _is_there(adventure.npc, opponent.person)
                    else None
                ),
                seen_as=seen_as,
            )
        )
    an_encounter = partial(_encounter, adventure)
    entered = [path for path in saved.entered if _is_there(adventure.resolve, path)]
    return SessionState(
        party=saved.party,
        encounter=saved.encounter,
        opponents=opponents,
        initiative=saved.initiative,
        plan=saved.plan,
        revealed=[p for p in saved.revealed if _is_there(partial(revealed_item, adventure), p)],
        people=[p for p in saved.people if _is_there(adventure.npc, p.id)],
        entered=entered,
        location=saved.location,
        area=saved.area if saved.area in entered else None,
        quests={id: s for id, s in saved.quests.items() if _is_there(adventure.quest, id)},
        drawn=[row for drawn in saved.drawn if (row := _drawn_row(adventure, drawn)) is not None],
        fight=saved.fight if saved.fight and _is_there(an_encounter, saved.fight) else None,
        played={p: how for p, how in saved.played.items() if _is_there(an_encounter, p)},
    )


def _encounter(adventure: AdventureRepository, path: str) -> None:
    """Raises `UnknownContent` when the path names no encounter, or something else by now."""
    found = adventure.resolve(path)
    if not isinstance(found, Nested) or found.kind != "encounter":
        raise UnknownContent(f"{path!r} is not an encounter any more")


def _drawn_row(adventure: AdventureRepository, saved: SavedRow) -> DrawnRow | None:
    if not _is_there(adventure.table, saved.table):
        return None
    table = adventure.table(saved.table)
    for row in table.rows:
        if row.range[0] == saved.result:
            return DrawnRow(table, row)
    logger.warning("Dropped a row %r no longer has: %d", saved.table, saved.result)
    return None


def _is_there(look_up: Callable[[str], object], name: str) -> bool:
    try:
        look_up(name)
    except UnknownContent as error:
        logger.warning("Dropped what the adventure no longer has: %s", error)
        return False
    return True
