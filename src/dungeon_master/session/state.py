"""The state of one session at the table.

Held in memory, and saved after every turn (`dungeon_master.saves`): a new
field here needs its place in the saved game too. Only tools change what is
held here, except the party, which the players enter and may change between fights.

Some of it is public — the party, the `Encounter` and how a quest stands — and
reaches the table as events. The rest is hidden: the opponents' state, the initiative behind the
turn order, the encounters that were played, the rows that have come up on a table and the
dungeon master's plan.
Nothing sends that to the table's stream; the game master view shows it, from
the journal.
"""

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..adventure.models import Monster, RandomTable, TableRow
from ..rules.dice import RollRecord
from ..rules.encounter import Outcome, Size
from ..rules.initiative import InitiativeEntry
from .party import Character, Condition


class Combatant(BaseModel):
    """One place in the turn order."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    kind: Literal["character", "opponent"]
    id: str
    name: str


class EncounterOpponent(BaseModel):
    """One opponent as the table may know it: who it is, and whether it is down or has left."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    id: str = Field(description="Unique in the encounter: ogre, or mill-rat-2 among several.")
    name: str = Field(description="As the table reads it: Ogre, or Mill Rat 2 among several.")
    down: bool = Field(description="At 0 hit points: it takes no more turns.")
    left: bool = Field(
        default=False,
        description="Out of the fight without being down: it fled, surrendered or was driven off.",
    )
    portrait: str | None = Field(
        default=None, description="The id to ask /api/session/assets for, if it has one."
    )


class Encounter(BaseModel):
    """What the table may know about the encounter (docs/domain/combat.md).

    The opponents' numbers are not here: they are hidden from the table and
    belong to each opponent's own state.
    """

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        json_schema_serialization_defaults_required=True,
    )

    opponents: list[EncounterOpponent] = Field(min_length=1)
    round: int = Field(default=0, ge=0, description="0 until the turn order is fixed.")
    turn_order: list[Combatant] = Field(default_factory=list)
    current_turn: int | None = Field(
        default=None, ge=0, description="Index into turn_order of whoever acts now."
    )
    outcome: Outcome | None = Field(default=None, description="Set when the encounter has ended.")


QuestState = Literal["accepted", "completed"]
"""How a quest stands that the party has heard of and taken on. An untouched one has no state."""


class Acquaintance(BaseModel):
    """Someone the party has met."""

    id: str
    known_as: str | None = Field(
        description="What the party calls them until it learns their name, then None."
    )


@dataclass
class OpponentState:
    """One opponent during the encounter. Hidden from the table, but for its name.

    `name` is what the table reads.

    Each opponent has its own `initiative` roll.
    """

    id: str
    name: str
    monster: Monster
    size: Size
    """Its stat block's, until it splits: each of the two is one size smaller."""
    current_hit_points: int
    initiative: RollRecord
    conditions: list[Condition] = field(default_factory=list)
    attacks_this_turn: int = 0
    left: bool = False
    """Whether it is out of a fight that goes on, without being down: it fled, for one."""
    person: str | None = None
    """The id of the person it is, if it is one of the adventure's. Its name is then theirs."""
    seen_as: Monster | None = None
    """What it looks like while it is in disguise, None once it has shown itself. Until then its
    id and `name` are that monster's; `monster` is always what it is."""

    @property
    def down(self) -> bool:
        return self.current_hit_points == 0

    @property
    def standing(self) -> bool:
        """Whether it still takes part in the fight."""
        return not self.down and not self.left


@dataclass(frozen=True)
class DrawnRow:
    """A row that has come up, of a table whose rows come up only once."""

    table: RandomTable
    row: TableRow


@dataclass
class SessionState:
    """Everything durable about the session."""

    party: list[Character] = field(default_factory=list)
    encounter: Encounter | None = None
    fight: str | None = None
    """The path of the adventure's encounter that is running. None for a fight put together from
    monster ids, and when none is running. Hidden."""
    played: dict[str, Outcome] = field(default_factory=dict)
    """How each of the adventure's encounters ended, by its path, in the order they were first
    played. Of one played twice, the last outcome. Hidden."""
    opponents: list[OpponentState] = field(default_factory=list)
    """The current or last encounter's opponents, in the order they were listed."""
    initiative: dict[str, InitiativeEntry] = field(default_factory=dict)
    """The characters' reported initiative, in the order it was reported."""
    plan: str | None = None
    """What the dungeon master intends, as it last wrote it. Hidden (ADR-0006)."""
    revealed: list[str] = field(default_factory=list)
    """The paths of the secrets and read-aloud blocks the party has discovered, in that order."""
    people: list[Acquaintance] = field(default_factory=list)
    """The people the party has met, in that order."""
    location: str | None = None
    """The id of the location the party is at, or on its way to. None in the built-in fight."""
    entered: list[str] = field(default_factory=list)
    """The paths of the areas the party has been in, in the order it first entered them."""
    area: str | None = None
    """The path of the area it is in now, as far as the dungeon master has said. In `location`."""
    quests: dict[str, QuestState] = field(default_factory=dict)
    """How the game's quests stand, by id, in the order they were accepted."""
    drawn: list[DrawnRow] = field(default_factory=list)
    """The rows that have come up, in that order, of the tables whose rows come up only once."""

    def character(self, character_id: str) -> Character | None:
        return next((c for c in self.party if c.id == character_id), None)

    def opponent(self, opponent_id: str) -> OpponentState | None:
        return next((o for o in self.opponents if o.id == opponent_id), None)
