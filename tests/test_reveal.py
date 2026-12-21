"""Revealing what the party discovers (#89, ADR-0002, ADR-0003).

On the example package in `tests/fixtures/the-old-mill/` (original content).
The tool runs through the ToolBox, as the agent calls it, and in a session
against a scripted dungeon master, as at the table.
"""

from pathlib import Path

import pytest
from fakes import Call, FixedDice, Say, ScriptedDungeonMaster

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.adventure.paths import known_connections, nested
from dungeon_master.events.contract import DeclaredAction
from dungeon_master.journal import Journal
from dungeon_master.orchestration.session import TableSession
from dungeon_master.session.state import SessionState
from dungeon_master.tools.toolbox import ToolBox

pytestmark = pytest.mark.anyio

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
ADVENTURE = FileSystemAdventureRepository(EXAMPLE)
MILL = ADVENTURE.location("old-mill")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def state() -> SessionState:
    return SessionState()


@pytest.fixture
def published() -> list:
    return []


@pytest.fixture
def toolbox(state: SessionState, published: list) -> ToolBox:
    return ToolBox(
        state, published.append, adventure=ADVENTURE, dice=FixedDice(), journal=Journal("test")
    )


def reveal(toolbox: ToolBox, path: str):
    return toolbox.call("reveal", {"path": path})


def test_nothing_is_revealed_when_a_session_starts(state: SessionState) -> None:
    assert state.revealed == set()


def test_a_secret_reveals_its_on_discovery_blocks_and_returns_their_text(
    toolbox: ToolBox, state: SessionState
) -> None:
    result = reveal(toolbox, "old-mill/a3/trapdoor")

    assert result.ok
    assert state.revealed == {"old-mill/a3/trapdoor", "old-mill/a3/trapdoor/found"}
    assert result.data["revealed"] == ["old-mill/a3/trapdoor", "old-mill/a3/trapdoor/found"]
    assert result.data["read_aloud"] == [
        {
            "path": "old-mill/a3/trapdoor/found",
            "text": ["Under the last sack: an iron ring set in the floor."],
        }
    ]


def test_a_secrets_own_notes_stay_out_of_the_result(toolbox: ToolBox) -> None:
    result = reveal(toolbox, "old-mill/a3/trapdoor")

    (secret,) = MILL.areas[2].secrets
    assert not any(note in str(result.data) for note in secret.gm_notes)


def test_a_read_aloud_block_is_revealed_with_its_text(
    toolbox: ToolBox, state: SessionState
) -> None:
    result = reveal(toolbox, "old-mill/a3/enter")

    assert state.revealed == {"old-mill/a3/enter"}
    assert result.data["read_aloud"] == [
        {
            "path": "old-mill/a3/enter",
            "text": ["Sacks of grain, gnawed open. Something scurries behind them."],
        }
    ]


def test_revealing_changes_nothing_the_table_sees(toolbox: ToolBox, published: list) -> None:
    reveal(toolbox, "old-mill/a3/trapdoor")

    assert published == []


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("old-mill/a9", "No path 'old-mill/a9' in this adventure."),
        ("old-barn/a3/trapdoor", "No path 'old-barn/a3/trapdoor': no location 'old-barn'"),
        ("old-mill/a3", "'old-mill/a3' names an area, not a secret or a read-aloud block."),
        ("old-mill/a3/rats", "'old-mill/a3/rats' names an encounter, not a secret or a read-aloud"),
        ("miller-tobin", "'miller-tobin' names an entity, not a secret or a read-aloud block."),
    ],
)
def test_a_path_that_names_no_secret_or_block_is_refused(
    toolbox: ToolBox, state: SessionState, path: str, reason: str
) -> None:
    result = reveal(toolbox, path)

    assert not result.ok
    assert result.reason.startswith(reason)
    assert state.revealed == set()


def test_a_path_already_revealed_is_refused(toolbox: ToolBox, state: SessionState) -> None:
    reveal(toolbox, "old-mill/a3/trapdoor")

    again = reveal(toolbox, "old-mill/a3/trapdoor")
    block = reveal(toolbox, "old-mill/a3/trapdoor/found")

    assert again.reason == "'old-mill/a3/trapdoor' is already revealed."
    assert block.reason == "'old-mill/a3/trapdoor/found' is already revealed."
    assert state.revealed == {"old-mill/a3/trapdoor", "old-mill/a3/trapdoor/found"}


# What the party knows of the way through a location.


def connections(revealed: set[str]) -> set[tuple[str, str]]:
    return {(area.id, c.to) for area, c in known_connections(MILL, revealed)}


def test_a_connection_behind_a_secret_is_unknown_until_the_secret_is_revealed() -> None:
    assert ("a3", "a5") not in connections(set())
    assert ("a3", "a5") in connections({"old-mill/a3/trapdoor"})


def test_a_connection_without_a_secret_is_known_from_the_start() -> None:
    every = {(area.id, c.to) for area in MILL.areas for c in area.connections}

    assert connections(set()) == every - {("a3", "a5")}


# What reaches the table.


def hidden_texts(revealed: set[str]) -> list[str]:
    """Every block's text and every secret's notes the party has not discovered."""
    texts = []
    for location in ("old-mill", "crow-creek"):
        for item in nested(ADVENTURE.location(location)):
            if item.path in revealed:
                continue
            if item.kind == "read-aloud block":
                texts += item.item.text
            elif item.kind == "secret":
                texts += item.item.gm_notes
    return texts


async def test_no_table_event_carries_what_the_party_has_not_discovered() -> None:
    table = TableSession(
        ScriptedDungeonMaster(
            Say("You shift the sacks. "),
            Call("reveal", {"path": "old-mill/a3/trapdoor"}),
            Say("Something is under them."),
        ),
        adventure=ADVENTURE,
    )
    before = hidden_texts(table.state.revealed)

    table.declare_action(DeclaredAction(text="I move the sacks"))
    await table.turns.wait()
    table.events.close()
    sent = [event.model_dump_json() async for _, event in table.events.subscribe()]

    assert table.state.revealed == {"old-mill/a3/trapdoor", "old-mill/a3/trapdoor/found"}
    after = hidden_texts(table.state.revealed)
    assert len(after) < len(before)
    for text in before:
        assert not any(text in event for event in sent), text
