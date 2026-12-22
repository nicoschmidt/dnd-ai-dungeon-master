"""A dungeon master that is not there yet.

Until the agent runs on a model (#32), the backend answers every action with
this: it says so, word by word, so the stream and the page can be seen working
at the table — and with `curl -N` — without a model or a credential.
"""

import asyncio
import re
from collections.abc import AsyncIterator, Sequence

from ..events.contract import DeclaredAction
from ..events.story import StoryEvent
from ..tools.toolbox import ToolBox
from .agent import TurnRecord


class StandInDungeonMaster:
    def __init__(self, delay: float = 0.05) -> None:
        self._delay = delay
        self.last_turn: TurnRecord | None = None

    async def take_turn(
        self, action: DeclaredAction | None, tools: ToolBox, story: Sequence[StoryEvent]
    ) -> AsyncIterator[str]:
        text = f"No dungeon master is connected yet. {_answer(action, tools)}"
        for word in re.findall(r"\S+\s*", text):
            await asyncio.sleep(self._delay)
            yield word


def _answer(action: DeclaredAction | None, tools: ToolBox) -> str:
    if action is None:
        return "The party is entered. What do you do?"
    speaker = next((c.name for c in tools.party() if c.id == action.character_id), None)
    return f"You declared{f', {speaker}' if speaker else ''}: {action.text}"
