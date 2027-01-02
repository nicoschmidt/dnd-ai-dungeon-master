"""The one door through which the dungeon master changes durable state."""

import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from ..adventure.models import Handout, Location, Quest
from ..adventure.repository import AdventureRepository
from ..adventure.paths import Nested
from ..adventure.showing import image_of, portrait_of, revealed_item
from ..events.contract import (
    EncounterUpdated,
    PartyUpdated,
    PeopleUpdated,
    Person,
    QuestProgress,
    QuestsUpdated,
    ReadAloudRevealed,
    Shown,
    SketchUpdated,
    TableEvent,
)
from ..journal import (
    DrawnTableRow,
    EncounterPlayed,
    Journal,
    Opponent,
    OpponentUpdated,
    PlanUpdated,
    QuestStarted,
    Revealed,
    Rolled,
    RowsDrawn,
    SceneStarted,
    StateEvent,
    ToolCalled,
    quest_started,
    scene_started,
)
from ..rules.dice import RandomSource
from ..rules.encounter import Outcome
from ..session.holding import Holding, of_adventure
from ..session.party import Character
from ..session.sketch import NO_SKETCH, Sketch, draw
from ..session.state import Acquaintance, DrawnRow, Encounter, QuestState, SessionState
from .context import ToolContext
from .registry import TOOLS, ToolSpec
from .result import ToolResult


PublicEvent = PartyUpdated | EncounterUpdated | PeopleUpdated | QuestsUpdated | SketchUpdated
RevealEvent = ReadAloudRevealed | Shown
HiddenEvent = OpponentUpdated | Revealed | EncounterPlayed | RowsDrawn


class ToolBox:
    """Runs tools against the session state, tells the table what changed, and journals it.

    Every call is checked, run and compared: arguments that do not fit the
    tool's schema are refused before the handler sees them, and when the party
    or the encounter differs afterwards, the matching state event is
    published. That is what makes ADR-0002's third commitment checkable: no
    number reaches the status panel except through here. In the same way, a
    read-aloud block newly among the revealed paths is published as
    `read_aloud`, and a handout or an image as `shown`, so nothing of the
    adventure reaches the table unrevealed.

    The opponents' state, the revealed paths, the encounters played, the rows drawn
    from tables and the plan are compared too, but never published: they are hidden.
    Their changes go to the journal only, which the game master's stream carries.

    Every call is journaled (ADR-0006), refusals included: the call itself,
    then each roll it made, then the scene the party has come to, then each quest that
    has become available, then each state event it caused, then the plan it wrote.

    `places` and `quests` are what the game has. A game that plays the adventure has
    `begins_at` in their place, where it began: what it has then follows from how its
    quests stand, and grows while it is played (ADR-0012).
    """

    def __init__(
        self,
        state: SessionState,
        publish: Callable[[TableEvent], object],
        *,
        adventure: AdventureRepository,
        dice: RandomSource,
        journal: Journal,
        places: Sequence[Location] = (),
        quests: Sequence[Quest] = (),
        begins_at: str | None = None,
        tools: Iterable[ToolSpec] = TOOLS,
    ) -> None:
        self._state = state
        fixed = Holding(tuple(places), tuple(quests))

        def holds() -> Holding:
            if begins_at is None:
                return fixed
            return of_adventure(adventure, begins_at, state.location, state.quests)

        self._context = ToolContext(state, adventure, dice, holds)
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

    def people(self) -> list[Acquaintance]:
        """The people the party has met, to read. A copy: changes go through `call`."""
        return [p.model_copy() for p in self._state.people]

    def whereabouts(self) -> tuple[Location | None, str | None]:
        """The location the party is at, and the path of its area there, if it is recorded."""
        return self._context.location, self._state.area

    def quests(self) -> list[tuple[Quest, QuestState | None]]:
        """The game's quests, and how each stands: None while the party has not accepted it."""
        return [(quest, self._state.quests.get(quest.id)) for quest in self._context.quests]

    def state(self) -> SessionState:
        """All of the state, hidden parts included, to read. A copy: changes go through `call`."""
        return deepcopy(self._state)

    def restate(self) -> None:
        """Tell the table and the journal the state a resumed game starts with.

        What was read aloud or shown is not repeated: the story has it.
        """
        now = self._snapshot()
        self._record(
            self._public_events(_NOTHING, now), _hidden_events(_NOTHING, now), _NOTHING, now, None
        )

    def call(self, name: str, arguments: Mapping[str, Any]) -> ToolResult:
        started = time.perf_counter()
        before = self._snapshot()
        had = [quest.id for quest in self._context.quests]
        result = self._run(name, arguments)
        # Compared whatever the result, so the table never sees stale state
        # even if a handler changed something and then refused.
        after = self._snapshot()
        table = [*self._public_events(before, after), *self._reveals(before, after)]
        hidden = _hidden_events(before, after)
        data = result.model_dump(mode="json")["data"]
        call = self._journal.write(
            ToolCalled,
            name=name,
            arguments=dict(arguments),
            ok=result.ok,
            result=data,
            reason=result.reason,
            events=[event.type for event in [*table, *hidden]],
            duration_ms=(time.perf_counter() - started) * 1000,
        )
        for roll in data.get("rolls", []):
            self._journal.write(Rolled, tool_call=call.seq, **roll)
        location = self._context.location
        if location is not None and after.location != before.location:
            self._journal.write(SceneStarted, **scene_started(location))
        for quest in self._context.quests:
            if quest.id not in had:
                self._journal.write(QuestStarted, **quest_started(quest))
        self._record(table, hidden, before, after, call.seq)
        return result

    def _record(
        self,
        table: Sequence[PublicEvent | RevealEvent],
        hidden: Sequence[HiddenEvent],
        before: "_Snapshot",
        after: "_Snapshot",
        tool_call: int | None,
    ) -> None:
        """Journal what changed, then publish what the table may know of it."""
        for event in table:
            self._journal.write(StateEvent, stream="table", event=event, tool_call=tool_call)
        for event in hidden:
            self._journal.write(StateEvent, stream="game_master", event=event, tool_call=tool_call)
        if after.plan != before.plan and after.plan is not None:
            self._journal.write(PlanUpdated, tool_call=tool_call, plan=after.plan)
        for event in table:
            self._publish(event)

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

    def _snapshot(self) -> "_Snapshot":
        encounter = self._state.encounter
        return _Snapshot(
            party=[c.model_dump() for c in self._state.party],
            encounter=encounter.model_dump() if encounter else None,
            opponents=tuple(
                Opponent(
                    id=o.id,
                    monster=o.monster.id,
                    name=o.monster.name if o.seen_as else o.name,
                    seen_as=o.name if o.seen_as else None,
                    size=o.size,
                    armour_class=o.monster.armour_class,
                    current_hit_points=o.current_hit_points,
                    max_hit_points=o.monster.hit_points,
                    conditions=list(o.conditions),
                    attacks_this_turn=o.attacks_this_turn,
                    left=o.left,
                    initiative=o.initiative.total,
                )
                for o in self._state.opponents
            ),
            plan=self._state.plan,
            revealed=tuple(self._state.revealed),
            people=tuple(p.model_copy() for p in self._state.people),
            location=self._state.location,
            entered=tuple(self._state.entered),
            area=self._state.area,
            quests=tuple(self._state.quests.items()),
            drawn=tuple(self._state.drawn),
            played=dict(self._state.played),
        )

    def _public_events(self, before: "_Snapshot", after: "_Snapshot") -> list[PublicEvent]:
        events: list[PublicEvent] = []
        if after.party != before.party:
            events.append(PartyUpdated(party=[c.model_copy(deep=True) for c in self._state.party]))
        if after.encounter != before.encounter:
            encounter = self._state.encounter
            events.append(
                EncounterUpdated(encounter=encounter.model_copy(deep=True) if encounter else None)
            )
        if after.people != before.people:
            events.append(PeopleUpdated(people=[self._person(p) for p in after.people]))
        if after.quests != before.quests:
            quest = self._context.adventure.quest
            events.append(
                QuestsUpdated(
                    quests=[
                        QuestProgress(id=id, name=quest(id).name, state=state)
                        for id, state in after.quests
                    ]
                )
            )
        sketch = self._sketch(after)
        if sketch != self._sketch(before):
            events.append(SketchUpdated(sketch=sketch or NO_SKETCH))
        return events

    def _sketch(self, at: "_Snapshot") -> Sketch | None:
        """The players' map of the place the party is at. None while there is nothing on it."""
        location = next((p for p in self._context.places if p.id == at.location), None)
        if location is None:
            return None
        entered = [path for path in at.entered if path.startswith(f"{location.id}/")]
        return draw(self._context.adventure, location, entered, at.area, at.revealed)

    def _person(self, met: Acquaintance) -> Person:
        adventure = self._context.adventure
        npc = adventure.npc(met.id)
        return Person(name=met.known_as or npc.name, portrait=portrait_of(adventure, npc))

    def _reveals(self, before: "_Snapshot", after: "_Snapshot") -> list[RevealEvent]:
        adventure = self._context.adventure
        events: list[RevealEvent] = []
        for path in after.revealed[len(before.revealed) :]:
            found = revealed_item(adventure, path)
            if not isinstance(found, Nested):
                image = image_of(adventure, found)
                handout = found if isinstance(found, Handout) else None
                events.append(
                    Shown(
                        id=path,
                        name=handout.name if handout else None,
                        text=list(handout.text) if handout else [],
                        image=image.id if image else None,
                        caption=image.caption if image else None,
                    )
                )
            elif found.kind == "read-aloud block":
                events.append(ReadAloudRevealed(path=path, text=list(found.item.text)))
        return events


@dataclass(frozen=True)
class _Snapshot:
    """What a call is compared on: the public state, and the hidden."""

    party: list[dict[str, Any]]
    encounter: dict[str, Any] | None
    opponents: tuple[Opponent, ...]
    plan: str | None
    revealed: tuple[str, ...]
    people: tuple[Acquaintance, ...]
    location: str | None
    entered: tuple[str, ...]
    area: str | None
    quests: tuple[tuple[str, QuestState], ...]
    drawn: tuple[DrawnRow, ...]
    played: dict[str, Outcome]


_NOTHING = _Snapshot(
    party=[],
    encounter=None,
    opponents=(),
    plan=None,
    revealed=(),
    people=(),
    location=None,
    entered=(),
    area=None,
    quests=(),
    drawn=(),
    played={},
)


def _hidden_events(before: _Snapshot, after: _Snapshot) -> list[HiddenEvent]:
    events: list[HiddenEvent] = [
        OpponentUpdated(opponent=opponent)
        for opponent in after.opponents
        if opponent not in before.opponents
    ]
    if discovered := after.revealed[len(before.revealed) :]:
        events.append(Revealed(paths=list(discovered)))
    events += [
        EncounterPlayed(path=path, outcome=outcome)
        for path, outcome in after.played.items()
        if before.played.get(path) != outcome
    ]
    changed = {d.table.id: d.table for d in after.drawn[len(before.drawn) :]}
    for id, table in changed.items():
        rows = [d.row for d in after.drawn if d.table.id == id]
        events.append(
            RowsDrawn(
                table=id,
                name=table.name,
                rows=[
                    DrawnTableRow(
                        first=row.range[0], last=row.range[1], text=list(row.text), true=row.true
                    )
                    for row in rows
                ],
                left=len(table.rows) - len(rows),
            )
        )
    return events
