"""The events on the table's stream, and the declared action that starts a turn.

One turn has no declared action: the opening, which the entered party starts.

Narration and state are separate event types (ADR-0005, commitment 2): a
number on the status panel arrives as `party_updated`, never inside
`narration_delta`. The set of event types is closed by construction, because
`TableEvent` is a discriminated union on `type`.

The wire format is versioned. Change it deliberately: bump `CONTRACT_VERSION`
when an existing shape changes (an addition does not), regenerate the schema
and the client's types, and describe the change in docs/event-contract.md.

`CharacterEntry` and `PartyEntry`, the body of `PUT /api/session/party`, live
with the party in session state and are part of this contract too. So are
`StartScreen`, what the group can choose from, `SessionStart` or
`SessionResume`, its choice, and `SessionSave`, a name for the running game.
"""

__all__ = [
    "CONTRACT_VERSION",
    "AdventureChoice",
    "Character",
    "CharacterEntry",
    "DeclaredAction",
    "EncounterUpdated",
    "FightChoice",
    "GameChoice",
    "GamePlayed",
    "GameProblem",
    "LevelRange",
    "NarrationDelta",
    "NoSession",
    "NotSaved",
    "PartyEntry",
    "PartyUpdated",
    "PeopleUpdated",
    "Person",
    "QuestChoice",
    "QuestProgress",
    "QuestsUpdated",
    "ReadAloudRevealed",
    "SceneChoice",
    "SessionResume",
    "SessionSave",
    "SessionStart",
    "Shown",
    "SketchUpdated",
    "StartScreen",
    "TableError",
    "TableEvent",
    "TurnFinished",
    "TurnStarted",
    "table_event_adapter",
]

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from ..session.party import Character, CharacterEntry, PartyEntry
from ..session.sketch import Sketch
from ..session.state import Encounter, QuestState

CONTRACT_VERSION = 4


class _Model(BaseModel):
    # In the serialisation schema, fields with defaults are always present, so
    # the generated TypeScript types do not make `type` optional.
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class DeclaredAction(_Model):
    """What a player typed: the declared action and the dice they rolled."""

    text: str = Field(min_length=1, max_length=2000)
    character_id: str | None = Field(
        default=None, description="The acting character, when the client knows it."
    )


class TurnStarted(_Model):
    """The dungeon master is answering a declared action, or opening the scene."""

    type: Literal["turn_started"] = "turn_started"
    turn_id: str
    action: DeclaredAction | None = Field(
        description="The declared action as the player sent it; null when the turn is the opening."
    )
    speaker: str | None = Field(
        default=None,
        description="The acting character's name when they acted, which the story keeps when "
        "they leave the party. Null when the action is the table's, and for the opening.",
    )


class NarrationDelta(_Model):
    """The next piece of narration, as the model writes it."""

    type: Literal["narration_delta"] = "narration_delta"
    turn_id: str
    text: str


class TurnFinished(_Model):
    """The dungeon master has finished answering; the next action may be declared."""

    type: Literal["turn_finished"] = "turn_finished"
    turn_id: str


class PartyUpdated(_Model):
    """The whole party as the backend holds it, after a tool changed it."""

    type: Literal["party_updated"] = "party_updated"
    party: list[Character]


class EncounterUpdated(_Model):
    """The public state of the encounter, after a tool changed it."""

    type: Literal["encounter_updated"] = "encounter_updated"
    encounter: Encounter | None


class Person(_Model):
    """Someone the party has met, as the table may know them.

    Without the person's id, which tells the name.
    """

    name: str = Field(
        description="Their name, or a description for as long as the party does not know it."
    )
    portrait: str | None = Field(
        description="The id to ask /api/session/assets for, if they have one."
    )


class PeopleUpdated(_Model):
    """Everyone the party has met, in that order, after one was introduced or named."""

    type: Literal["people_updated"] = "people_updated"
    people: list[Person]


class QuestProgress(_Model):
    """A quest the party has accepted, as the table may know it: never what it is about.

    Its objective, reward and notes can hold secrets, and reach the table as narration.
    """

    id: str = Field(description="The quest's id in the adventure.")
    name: str
    state: QuestState


class QuestsUpdated(_Model):
    """Every quest the party has accepted, in that order, after one was accepted or completed."""

    type: Literal["quests_updated"] = "quests_updated"
    quests: list[QuestProgress]


class SketchUpdated(_Model):
    """The players' map, after the party entered an area, found a way or travelled.

    It shows the location the party is at, and is empty while there is nothing to draw of it.
    """

    type: Literal["sketch_updated"] = "sketch_updated"
    sketch: Sketch


class ReadAloudRevealed(_Model):
    """A read-aloud block the dungeon master revealed, word for word.

    The table shows it as boxed text, set apart from the narration. Only a
    revealed block is ever sent: its text is the adventure's own, and reaches
    the table no other way.
    """

    type: Literal["read_aloud"] = "read_aloud"
    path: str = Field(description="Where the block sits in the adventure: old-mill/a3/enter.")
    text: list[str] = Field(description="Its paragraphs, unchanged.")


class Shown(_Model):
    """A handout or an image the dungeon master showed the party.

    The table shows it in the narration, and can open it again. A handout has a
    name and a text, and an image if it has one for the players; an image alone
    has neither name nor text.
    """

    type: Literal["shown"] = "shown"
    id: str = Field(description="The handout's id, or the image's.")
    name: str | None
    text: list[str] = Field(description="The handout's paragraphs, unchanged.")
    image: str | None = Field(description="The id to ask /api/session/assets for.")
    caption: str | None = Field(description="The image's.")


ErrorCode = Literal[
    "agent_failed",
    "authentication_failed",
    "credential_mismatch",
    "usage_limit_reached",
]


class TableError(_Model):
    """Something went wrong that the table should know about.

    The message is written for the table. It never carries an exception's
    text, which could carry a credential (ADR-0007).
    """

    type: Literal["error"] = "error"
    code: ErrorCode
    message: str
    turn_id: str | None = None


class NoSession(_Model):
    """No session is running, so the page shows the start screen.

    The only event that belongs to no session: the stream sends it when it is
    opened with none running, and when the running one ends.
    """

    type: Literal["no_session"] = "no_session"


class NotSaved(_Model):
    """The game could not be saved. It goes on, and is saved again after the next turn."""

    type: Literal["not_saved"] = "not_saved"


TableEvent = Annotated[
    TurnStarted
    | NarrationDelta
    | TurnFinished
    | PartyUpdated
    | EncounterUpdated
    | PeopleUpdated
    | QuestsUpdated
    | SketchUpdated
    | ReadAloudRevealed
    | Shown
    | TableError
    | NoSession
    | NotSaved,
    Field(discriminator="type"),
]

table_event_adapter: TypeAdapter[TableEvent] = TypeAdapter(TableEvent)


class FightChoice(_Model):
    """One encounter of a location, to begin with. It has no name, so its place and opponents."""

    encounter: str = Field(description="Its path in the adventure.")
    place: Literal["area", "on_the_way", "leaving"] = Field(
        description="In an area of the location, on the way to it, or when leaving it."
    )
    area: str | None = Field(description="The area's name, for one in an area.")
    opponents: list[str] = Field(description="The monsters' names, each once.")


class SceneChoice(_Model):
    """One location of an adventure, as a scene to play. Its name can give the story away."""

    id: str
    name: str
    fights: list[FightChoice]


class LevelRange(_Model):
    """The character levels something is meant for."""

    min: int
    max: int


class QuestChoice(_Model):
    """A quest that can be played. Its name can give the story away."""

    id: str
    name: str
    levels: LevelRange | None = Field(
        description="What its targets are meant for, from the lowest to the highest, where the "
        "package says so."
    )


class AdventureChoice(_Model):
    """An adventure the group can choose. Titles, names and levels, no other adventure text."""

    id: str
    title: str
    from_beginning: bool = Field(
        description="Whether the place it starts in can be played. The game then has all quests "
        "of the adventure, and the party finds them where they are given."
    )
    quests: list[QuestChoice] = Field(
        description="Those with something to play at every place. The ones available from the "
        "start come first."
    )
    scenes: list[SceneChoice] = Field(
        description="Empty when it cannot be played; the backend's terminal says why."
    )


GameProblem = Literal[
    "unreadable",
    "newer_version",
    "adventure_missing",
    "adventure_refused",
    "scene_missing",
    "quest_missing",
    "monster_missing",
]


class GameChoice(_Model):
    """A saved game the group can continue, as far as the table may know it."""

    id: str
    name: str | None = Field(
        description="The name the group saved it under. None is a game's own save."
    )
    adventure: str | None = Field(
        description="Its title, or its id when it is not there. None is the built-in fight, "
        "or a file that cannot be read."
    )
    quests: list[str] = Field(
        description="The name of the quest it plays, if the group chose one. In a game that plays "
        "the adventure, those the party has accepted and not completed."
    )
    scene: str | None = Field(description="The name of the location the party is at.")
    party: list[str] = Field(description="The characters' names.")
    last_played: datetime
    problem: GameProblem | None = Field(description="Why it cannot be continued.")


class StartScreen(_Model):
    """What the start screen shows. The built-in fight is always there and not listed."""

    games: list[GameChoice] = Field(description="The saved games, the last played first.")
    adventures: list[AdventureChoice]
    party: PartyEntry | None = Field(
        description="The party entered last since the backend started, to fill the form with."
    )


class SessionStart(_Model):
    """What the group chose to play, and who plays it."""

    adventure: str | None = Field(default=None, description="None is the built-in fight.")
    scene: str | None = Field(
        default=None,
        description="A location of the adventure. Without one and without a quest, the game plays "
        "the adventure from its beginning, with all its quests.",
    )
    encounter: str | None = Field(
        default=None, description="The path of an encounter of the scene, to begin with."
    )
    quest: str | None = Field(
        default=None,
        description="A quest of the adventure. The game begins where it is given, so it comes "
        "without a scene.",
    )
    party: PartyEntry

    @model_validator(mode="after")
    def _somebody_plays(self) -> "SessionStart":
        if not self.party.characters:
            raise ValueError("a session needs at least one character")
        return self

    @model_validator(mode="after")
    def _a_fight_is_in_a_scene(self) -> "SessionStart":
        if self.encounter is not None and self.scene is None:
            raise ValueError("an encounter needs its scene")
        return self

    @model_validator(mode="after")
    def _a_quest_says_where_it_begins(self) -> "SessionStart":
        if self.quest is not None and self.adventure is None:
            raise ValueError("a quest needs its adventure")
        if self.quest is not None and self.scene is not None:
            raise ValueError("a quest begins where it is given, not in a chosen scene")
        return self


class SessionResume(_Model):
    """The saved game the group chose to open."""

    game: str = Field(description="Its id in the list.")


class SessionSave(_Model):
    """The name to save the running game under. It is the file's name."""

    name: str
    replace: bool = Field(
        default=False, description="Whether a game already saved under it is replaced."
    )


class GamePlayed(_Model):
    """What the running session plays, to suggest a name for it."""

    adventure: str | None = Field(description="Its title. None is the built-in fight.")
    scene: str | None = Field(description="The name of the location the party is at.")
