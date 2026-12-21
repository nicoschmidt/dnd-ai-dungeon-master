"""The one door through which the dungeon master changes durable state."""

import time
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from pydantic import ValidationError

from ..adventure.repository import AdventureRepository
from ..events.contract import EncounterUpdated, PartyUpdated, TableEvent
from ..journal import Journal, Rolled, StateEvent, ToolCalled
from ..rules.dice import RandomSource
from ..session.party import Character
from ..session.state import Encounter, SessionState
from .context import ToolContext
from .registry import TOOLS, ToolSpec
from .result import ToolResult


class ToolBox:
    """Runs tools against the session state, tells the table what changed, and journals it.

    Every call is checked, run and compared: arguments that do not fit the
    tool's schema are refused before the handler sees them, and when the party
    or the encounter differs afterwards, the matching state event is
    published. That is what makes ADR-0002's third commitment checkable: no
    number reaches the status panel except through here.

    The opponent's state is compared too, but never published: it is hidden.
    Its changes go to the journal only, as state events on the game master's
    stream, which the game master view (#34) will carry.

    Every call is journaled (ADR-0006), refusals included: the call itself,
    then each roll it made, then each state event it caused.
    """

    def __init__(
        self,
        state: SessionState,
        publish: Callable[[TableEvent], object],
        *,
        adventure: AdventureRepository,
        dice: RandomSource,
        journal: Journal,
        tools: Iterable[ToolSpec] = TOOLS,
    ) -> None:
        self._state = state
        self._context = ToolContext(state, adventure, dice)
        self._publish = publish
        self._journal = journal
        self._tools = {tool.name: tool for tool in tools}

    @property
    def specs(self) -> tuple[ToolSpec, ...]:
        return tuple(self._tools.values())

    def party(self) -> list[Character]:
        """The party, to read. A copy: changes go through `call`."""
        return [c.model_copy(deep=True) for c in self._state.party]

    def encounter(self) -> Encounter | None:
        """The public encounter, to read. A copy: changes go through `call`."""
        encounter = self._state.encounter
        return encounter.model_copy(deep=True) if encounter else None

    def call(self, name: str, arguments: Mapping[str, Any]) -> ToolResult:
        started = time.perf_counter()
        before = self._snapshot()
        result = self._run(name, arguments)
        # Compared whatever the result, so the table never sees stale state
        # even if a handler changed something and then refused.
        after = self._snapshot()
        table = self._table_events(before, after)
        hidden = self._hidden_events(before, after)
        data = result.model_dump(mode="json")["data"]
        call = self._journal.write(
            ToolCalled,
            name=name,
            arguments=dict(arguments),
            ok=result.ok,
            result=data,
            reason=result.reason,
            events=[event.type for event in table] + [event["type"] for event in hidden],
            duration_ms=(time.perf_counter() - started) * 1000,
        )
        for roll in data.get("rolls", []):
            self._journal.write(Rolled, tool_call=call.seq, **roll)
        for event in table:
            self._journal.write(
                StateEvent, stream="table", event=event.model_dump(mode="json"), tool_call=call.seq
            )
        for event in hidden:
            self._journal.write(StateEvent, stream="game_master", event=event, tool_call=call.seq)
        for event in table:
            self._publish(event)
        return result

    def _run(self, name: str, arguments: Mapping[str, Any]) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult.refused(f"No tool {name!r}. Tools: {', '.join(self._tools)}.")
        try:
            args = tool.arguments.model_validate(arguments)
        except ValidationError as error:
            problems = "; ".join(
                f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in error.errors()
            )
            return ToolResult.refused(f"Invalid arguments for {name}: {problems}.")
        return tool.handler(self._context, args)

    def _snapshot(self) -> dict[str, Any]:
        encounter = self._state.encounter
        opponent = self._state.opponent
        return {
            "party": [c.model_dump(mode="json") for c in self._state.party],
            "encounter": encounter.model_dump(mode="json") if encounter else None,
            "opponent": None
            if opponent is None
            else {
                "monster": opponent.monster.id,
                "current_hit_points": opponent.current_hit_points,
                "conditions": list(opponent.conditions),
                "attacks_this_turn": opponent.attacks_this_turn,
                "initiative": opponent.initiative.total,
            },
        }

    def _table_events(self, before: dict[str, Any], after: dict[str, Any]) -> list[TableEvent]:
        events: list[TableEvent] = []
        if after["party"] != before["party"]:
            events.append(PartyUpdated(party=[c.model_copy(deep=True) for c in self._state.party]))
        if after["encounter"] != before["encounter"]:
            encounter = self._state.encounter
            events.append(
                EncounterUpdated(encounter=encounter.model_copy(deep=True) if encounter else None)
            )
        return events

    def _hidden_events(self, before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
        if after["opponent"] == before["opponent"]:
            return []
        return [{"type": "opponent_updated", "opponent": after["opponent"]}]
