"""A dungeon master that follows a script, so turns are testable without a model."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from dungeon_master.events.contract import DeclaredAction
from dungeon_master.events.story import StoryEvent
from dungeon_master.orchestration.agent import TurnRecord
from dungeon_master.orchestration.session import TableSession
from dungeon_master.session.party import Character
from dungeon_master.tools.result import ToolResult
from dungeon_master.tools.toolbox import ToolBox


@dataclass
class Say:
    text: str


@dataclass
class Call:
    tool: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass
class Hold:
    """Wait until the test releases the turn."""

    release: asyncio.Event


@dataclass
class Fail:
    message: str = "the model went away"


class ScriptedDungeonMaster:
    def __init__(self, *steps: Say | Call | Hold | Fail) -> None:
        self.steps = steps
        self.actions: list[DeclaredAction | None] = []
        self.stories: list[list[StoryEvent]] = []
        self.results: list[ToolResult] = []
        self.last_turn: TurnRecord | None = None

    async def take_turn(
        self, action: DeclaredAction | None, tools: ToolBox, story: Sequence[StoryEvent]
    ) -> AsyncIterator[str]:
        self.actions.append(action)
        self.stories.append(list(story))
        for step in self.steps:
            match step:
                case Say(text):
                    yield text
                case Call(tool, arguments):
                    self.results.append(tools.call(tool, arguments))
                case Hold(release):
                    await release.wait()
                case Fail(message):
                    raise RuntimeError(message)


class ScriptedScene:
    """A dungeon master that follows one script per turn, in the order the turns come."""

    def __init__(self, *turns: tuple[Say | Call, ...]) -> None:
        self._turns = [ScriptedDungeonMaster(*steps) for steps in turns]
        self.played: list[ScriptedDungeonMaster] = []
        self.last_turn: TurnRecord | None = None

    def take_turn(
        self, action: DeclaredAction | None, tools: ToolBox, story: Sequence[StoryEvent]
    ) -> AsyncIterator[str]:
        self.played.append(self._turns.pop(0))
        return self.played[-1].take_turn(action, tools, story)


def seat(table: TableSession) -> None:
    """Put Brann at the table without the opening that entering the party starts.

    For a test about a declared action, so its script plays that turn only.
    """
    table.state.party.append(
        Character(
            id="brann",
            name="Brann",
            character_class="Fighter",
            level=3,
            armour_class=16,
            max_hit_points=28,
            current_hit_points=28,
        )
    )


class FixedDice:
    """A random source that hands out a fixed sequence, and fails loudly.

    It fails when the sequence runs out, or when a value could not come from
    the die asked for, so a test cannot pass on dice it did not mean to roll.
    """

    def __init__(self, *values: int) -> None:
        self._values = list(values)

    def randint(self, a: int, b: int) -> int:
        if not self._values:
            raise AssertionError(f"the dice ran out: randint({a}, {b})")
        value = self._values.pop(0)
        if not a <= value <= b:
            raise AssertionError(f"{value} cannot come from randint({a}, {b})")
        return value

    def then(self, *values: int) -> "FixedDice":
        """Queue more values, for a test that rolls step by step."""
        self._values.extend(values)
        return self

    @property
    def unused(self) -> list[int]:
        return list(self._values)
