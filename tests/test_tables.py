"""Rolling on the adventure's tables, each row once (#177, ADR-0002, ADR-0009).

On the rumours of the example package in `tests/fixtures/the-old-mill/` (original
content): 1d6 over four rows, 1-2, 3-4, 5 and 6.
"""

import json
import shutil
from collections import Counter
from pathlib import Path
from random import Random

import pytest
from fakes import Call, FixedDice, Say, ScriptedScene
from table_client import client

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.api.app import create_app
from dungeon_master.journal import Journal, Rolled, RowsDrawn, StateEvent
from dungeon_master.orchestration.prompt import recap, scene_prompt
from dungeon_master.rules.tables import roll_on_table
from dungeon_master.saves.game import SavedState, restore, snapshot
from dungeon_master.session.state import SessionState
from dungeon_master.settings import Settings
from dungeon_master.tools.result import ToolResult
from dungeon_master.tools.toolbox import ToolBox

pytestmark = pytest.mark.anyio

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
RUMOURS = "crow-creek-rumours"
SOUL, LIGHTS, DEBTS, BIG = (
    "The miller sold his soul for a sack of gold.",
    "There are lights in the mill at night.",
    "Tobin owes the mayor more than he could ever grind.",
    "Something big lives under the mill.",
)
BRANN = {
    "name": "Brann",
    "character_class": "Fighter",
    "level": 3,
    "armour_class": 16,
    "max_hit_points": 28,
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def package(tmp_path: Path) -> Path:
    package = tmp_path / "adventures" / "mill"
    shutil.copytree(EXAMPLE, package)
    return package


def change_the_table(package: Path, **fields) -> None:
    file = package / "tables" / f"{RUMOURS}.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), **fields}))


class InCrowCreek:
    def __init__(
        self,
        *dice: int,
        package: Path = EXAMPLE,
        location: str = "crow-creek",
        state: SessionState | None = None,
    ) -> None:
        adventure = FileSystemAdventureRepository(package)
        self.state, self.published = state or SessionState(location=location), []
        self.journal = Journal("test")
        self.tools = ToolBox(
            self.state,
            self.published.append,
            adventure=adventure,
            dice=FixedDice(*dice),
            journal=self.journal,
            places=[adventure.location(location)],
        )

    def ask(self, table: str = RUMOURS) -> ToolResult:
        return self.tools.call("roll_on_table", {"table_id": table})

    def heard(self, times: int) -> list[str]:
        return [self.ask().data["text"][0] for _ in range(times)]


# The roll.


def test_the_row_of_the_result_comes_up_with_what_the_adventure_says_of_it() -> None:
    result = InCrowCreek(4).ask()

    assert result.ok
    assert result.data["text"] == [LIGHTS]
    assert (result.data["is_true"], result.data["refers_to"]) == (True, "old-mill")
    assert "Never say whether it is true" in result.data["note"]


def test_a_row_that_has_come_up_is_rolled_past_on_every_result_it_covers() -> None:
    creek = InCrowCreek(3, 4, 3, 6)

    assert creek.heard(2) == [LIGHTS, BIG]

    first, second = [r for r in creek.journal.records if isinstance(r, Rolled)]
    assert (first.dice, first.kept, first.total) == ([3], [3], 3)
    assert (second.dice, second.kept, second.total) == ([4, 3, 6], [6], 6)
    assert (second.purpose, second.expression) == ("Rumours in Crow Creek", "1d6")


def test_every_row_comes_up_once_and_then_there_is_nothing_new() -> None:
    creek = InCrowCreek(6, 1, 5, 3)

    assert creek.heard(4) == [BIG, SOUL, DEBTS, LIGHTS]

    result = creek.ask()
    assert not result.ok
    assert "Every row of 'crow-creek-rumours' has come up. There is nothing new" in result.reason
    assert len(creek.state.drawn) == 4


def test_a_table_that_may_repeat_does_and_nothing_is_remembered(package: Path) -> None:
    change_the_table(package, each_row_once=False)
    creek = InCrowCreek(5, 5, package=package)

    assert creek.heard(2) == [DEBTS, DEBTS]
    assert creek.state.drawn == []


@pytest.mark.parametrize(
    ("location", "table", "known"),
    [("crow-creek", "weather", RUMOURS), ("old-mill", RUMOURS, "none")],
)
def test_only_a_table_of_the_location_can_be_rolled_on(
    location: str, table: str, known: str
) -> None:
    creek = InCrowCreek(location=location)

    result = creek.ask(table)

    assert result.reason == f"No table {table!r} at this location. Tables: {known}."
    assert creek.state.drawn == []


def test_every_row_left_keeps_its_share_of_the_die() -> None:
    dice = Random(177)
    left = [(1, 2), (6, 6)]

    totals = Counter(roll_on_table(dice, "", "1d6", left).total for _ in range(6000))

    assert set(totals) == {1, 2, 6}
    assert all(1850 < count < 2150 for count in totals.values())


# Who learns of it.


def test_the_table_gets_no_event_and_the_game_master_view_gets_all_rows_so_far() -> None:
    creek = InCrowCreek(6, 3)
    creek.heard(2)

    assert creek.published == []
    events = [r for r in creek.journal.records if isinstance(r, StateEvent)]
    assert {event.stream for event in events} == {"game_master"}
    last = events[-1].event
    assert isinstance(last, RowsDrawn)
    assert (last.table, last.name, last.left) == (RUMOURS, "Rumours in Crow Creek", 2)
    assert [(r.first, r.last, r.text, r.true) for r in last.rows] == [
        (6, 6, [BIG], False),
        (3, 4, [LIGHTS], True),
    ]


def test_the_dungeon_master_is_told_the_table_but_not_its_rows() -> None:
    adventure = FileSystemAdventureRepository(EXAMPLE)

    prompt = scene_prompt("en", adventure, adventure.location("crow-creek"))

    assert (
        "- crow-creek-rumours: Rumours in Crow Creek. Each row comes up once in the game. "
        "Roll for each villager who is asked for news" in prompt
    )
    assert not any(row in prompt for row in (SOUL, LIGHTS, DEBTS, BIG))
    assert "roll_on_table" not in scene_prompt("en", adventure, adventure.location("old-mill"))


# A saved game.


def test_a_continued_game_goes_on_where_the_rumours_stopped() -> None:
    before = InCrowCreek(4, 6)
    before.heard(2)

    saved = SavedState.model_validate_json(snapshot(before.state).model_dump_json())
    state = restore(saved, FileSystemAdventureRepository(EXAMPLE))
    after = InCrowCreek(3, 6, 5, state=state)
    after.tools.restate()

    assert "text" not in str(saved.drawn)
    assert [(row.table, row.result) for row in saved.drawn] == [(RUMOURS, 3), (RUMOURS, 6)]
    told = recap([], state)
    assert f"Already come up on the table Rumours in Crow Creek: «{LIGHTS}» «{BIG}»" in told
    (restated,) = [r.event for r in after.journal.records if isinstance(r, StateEvent)]
    assert (len(restated.rows), restated.left) == (2, 2)
    assert after.heard(1) == [DEBTS]


def test_a_game_saved_before_has_none_and_what_the_package_lost_is_dropped(package: Path) -> None:
    creek = InCrowCreek(4, 6)
    creek.heard(2)
    saved = snapshot(creek.state)
    older = saved.model_dump(mode="json")
    del older["drawn"]

    rows = [{"range": [1, 5], "text": ["News."]}, {"range": [6, 6], "text": ["Other news."]}]
    change_the_table(package, rows=rows)
    changed = restore(saved, FileSystemAdventureRepository(package))
    (package / "tables" / f"{RUMOURS}.json").unlink()
    (package / "rules" / "rumours-at-the-kettle.json").unlink()
    town = package / "locations" / "crow-creek.json"
    town.write_text(json.dumps({**json.loads(town.read_text()), "tables": []}))
    without = restore(saved, FileSystemAdventureRepository(package))

    assert SavedState.model_validate(older).drawn == []
    assert [d.row.text for d in changed.drawn] == [("Other news.",)]
    assert without.drawn == []


async def test_at_the_table_the_stream_has_only_what_the_dungeon_master_tells(
    package: Path,
) -> None:
    written = package.parent.parent
    turn = (Call("roll_on_table", {"table_id": RUMOURS}), Say("The smith leans closer."))
    app = create_app(
        Path("no-build"),
        lambda system_prompt: ScriptedScene(turn),
        settings=Settings(
            adventures_dir=package.parent,
            journal_dir=written / "journal",
            saves_dir=written / "saves",
        ),
    )
    async with client(app) as http:
        start = {"adventure": "mill", "scene": "crow-creek", "party": {"characters": [BRANN]}}
        assert (await http.post("/api/session", json=start)).status_code == 204
        session = app.state.table.session
        await session.turns.wait()

    (drawn,) = session.state.drawn
    told = "".join(event.model_dump_json() for event in session.events.events)
    assert "The smith leans closer." in told
    assert drawn.row.text[0] not in told
    assert not any(word in told for word in (RUMOURS, "Rumours in Crow Creek", "roll_on_table"))
