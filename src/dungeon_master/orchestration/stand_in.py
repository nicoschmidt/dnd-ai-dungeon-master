"""A dungeon master that is not there yet.

Until the agent runs on a model (#32), the backend answers every action with
this: it says so, word by word, so the stream and the page can be seen working
at the table — and with `curl -N` — without a model or a credential.
"""

import asyncio
import re
from collections.abc import AsyncIterator

from ..events.contract import DeclaredAction
from ..tools.toolbox import ToolBox
from .agent import TurnRecord


class StandInDungeonMaster:
    def __init__(self, delay: float = 0.05) -> None:
        self._delay = delay
        self.last_turn: TurnRecord | None = None

    async def take_turn(self, action: DeclaredAction, tools: ToolBox) -> AsyncIterator[str]:
        speaker = next((c.name for c in tools.party() if c.id == action.character_id), None)
        declared = f"You declared, {speaker}" if speaker else "You declared"
        text = f"No dungeon master is connected yet. {declared}: {action.text}"
        for word in re.findall(r"\S+\s*", text):
            await asyncio.sleep(self._delay)
            yield word
