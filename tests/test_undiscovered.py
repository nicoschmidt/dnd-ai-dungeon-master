"""What the party has not discovered, for the game master view (#119, ADR-0006).

On the example package in `tests/fixtures/the-old-mill/` (original content),
against a scripted dungeon master.
"""

from pathlib import Path

import pytest
from fakes import Call, Say, ScriptedDungeonMaster, seat

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.adventure.paths import nested, secret_path
from dungeon_master.api.app import create_app
from dungeon_master.events.contract import DeclaredAction
from dungeon_master.journal import Revealed, SceneStarted, StateEvent, ToolCalled
from dungeon_master.orchestration.session import TableSession
from dungeon_master.settings import Settings

pytestmark = pytest.mark.anyio

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
ADVENTURE = FileSystemAdventureRepository(EXAMPLE)
MILL = ADVENTURE.location("old-mill")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def scene_of(table: TableSession) -> SceneStarted:
    (scene,) = [r for r in table.journal.records if isinstance(r, SceneStarted)]
    return scene


def test_the_scene_record_holds_every_block_secret_and_secret_way_of_the_location() -> None:
    table = TableSession(ScriptedDungeonMaster(), adventure=ADVENTURE, location=MILL)

    scene = scene_of(table)

    assert [r.type for r in table.journal.records] == ["session_started", "scene_started"]
    assert (scene.location, scene.name) == ("old-mill", MILL.name)
    assert [a.path for a in scene.areas] == [f"old-mill/{a.id}" for a in MILL.areas]
    blocks = [b.path for b in scene.arrival]
    blocks += [b.path for a in scene.areas for b in a.read_aloud]
    blocks += [b.path for a in scene.areas for s in a.secrets for b in s.on_discovery]
    secrets = [s.path for a in scene.areas for s in a.secrets]
    in_package = {item.path: item.kind for item in nested(MILL)}
    assert sorted(blocks) == sorted(p for p, k in in_package.items() if k == "read-aloud block")
    assert sorted(secrets) == sorted(p for p, k in in_package.items() if k == "secret")
    assert [(c.to, c.secret) for a in scene.areas for c in a.connections] == [
        (f"old-mill/{c.to}", secret_path("old-mill", a.id, c.secret))
        for a in MILL.areas
        for c in a.connections
        if c.secret
    ] == [("old-mill/a5", "old-mill/a3/trapdoor")]


def test_the_scene_record_carries_the_texts_notes_and_checks() -> None:
    scene = scene_of(TableSession(ScriptedDungeonMaster(), adventure=ADVENTURE, location=MILL))

    (grain_store,) = [a for a in scene.areas if a.path == "old-mill/a3"]
    (trapdoor,) = grain_store.secrets
    assert (grain_store.label, grain_store.name) == ("A3", "Grain store")
    assert trapdoor.path == "old-mill/a3/trapdoor"
    assert trapdoor.gm_notes == ["A trapdoor down to the cellar."]
    assert trapdoor.check is not None
    assert (trapdoor.check.ability, trapdoor.check.skill, trapdoor.check.dc) == (
        "wisdom",
        "perception",
        13,
    )
    assert [(b.path, b.text) for b in trapdoor.on_discovery] == [
        ("old-mill/a3/trapdoor/found", ["Under the last sack: an iron ring set in the floor."])
    ]


def test_the_scene_record_holds_no_other_locations_content() -> None:
    scene = scene_of(TableSession(ScriptedDungeonMaster(), adventure=ADVENTURE, location=MILL))

    wire = scene.model_dump_json()
    other = ADVENTURE.location("crow-creek")
    assert all(
        text not in wire
        for item in nested(other)
        for text in getattr(item.item, "text", ()) + getattr(item.item, "gm_notes", ())
    )
    assert '"old-mill/' in wire
    assert '"crow-creek/' not in wire


def test_without_a_package_there_is_no_scene_record() -> None:
    table = TableSession(ScriptedDungeonMaster())

    assert not any(isinstance(r, SceneStarted) for r in table.journal.records)


def test_the_app_records_the_scene_it_plays(tmp_path: Path) -> None:
    settings = Settings(
        adventures_dir=EXAMPLE.parent,
        journal_dir=tmp_path / "journal",
        dungeon_master="stand_in",
    )

    app = create_app(tmp_path / "no-build", settings=settings)

    assert scene_of(app.state.table.open("the-old-mill", "old-mill")).location == "old-mill"


async def test_revealing_the_trapdoor_journals_one_hidden_event_with_its_paths() -> None:
    table = TableSession(
        ScriptedDungeonMaster(
            Call("reveal", {"path": "old-mill/a3/trapdoor"}),
            Call("reveal", {"path": "old-mill/a3/trapdoor"}),
            Say("Something is under the sacks."),
        ),
        adventure=ADVENTURE,
        location=MILL,
    )

    seat(table)
    table.declare_action(DeclaredAction(text="I move the sacks"))
    await table.turns.wait()

    calls = [r for r in table.journal.records if isinstance(r, ToolCalled)]
    hidden = [
        r
        for r in table.journal.records
        if isinstance(r, StateEvent) and isinstance(r.event, Revealed)
    ]
    (event,) = hidden
    assert event.stream == "game_master"
    assert event.tool_call == calls[0].seq
    assert event.event.paths == ["old-mill/a3/trapdoor", "old-mill/a3/trapdoor/found"]
    assert "revealed" in calls[0].events
    assert not calls[1].ok
