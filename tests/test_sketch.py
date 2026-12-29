"""The players' map (#84): what the sketch shows, and what it must not.

On the example package in `tests/fixtures/the-old-mill/` (original content).
Its map is 400 by 300, so a box's x and w are stretched by 4/3 in the sketch.
"""

import json
import shutil
from pathlib import Path

import pytest
from fakes import Call, FixedDice, Say, ScriptedScene
from fastapi import FastAPI
from images import png
from table_client import client

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.api.app import create_app
from dungeon_master.events.contract import SketchUpdated
from dungeon_master.journal import Journal
from dungeon_master.orchestration.prompt import recap, scene_prompt, turn_prompt
from dungeon_master.saves.game import restore, snapshot
from dungeon_master.session.sketch import Sketch, SketchPlace
from dungeon_master.session.state import SessionState
from dungeon_master.settings import Settings
from dungeon_master.tools.toolbox import ToolBox

pytestmark = pytest.mark.anyio

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
YARD, MILL_ROOM, GRAIN_STORE, LOFT, CELLAR = (f"old-mill/a{n}" for n in range(1, 6))
TRAPDOOR = "old-mill/a3/trapdoor"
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


def change_the_mill(package: Path, change) -> None:
    file = package / "locations" / "old-mill.json"
    raw = json.loads(file.read_text())
    change({area["id"]: area for area in raw["areas"]})
    file.write_text(json.dumps(raw))


class AtTheMill:
    def __init__(self, package: Path = EXAMPLE) -> None:
        adventure = FileSystemAdventureRepository(package)
        self.state, self.published = SessionState(location="old-mill"), []
        self.tools = ToolBox(
            self.state,
            self.published.append,
            adventure=adventure,
            dice=FixedDice(10, 10),
            journal=Journal("test"),
            places=[adventure.location("old-mill")],
        )

    def enter(self, *paths: str) -> Sketch | None:
        """The sketch after entering them, one after the other."""
        for path in paths:
            assert self.tools.call("enter_area", {"path": path}).ok
        return self.sketch

    @property
    def sketch(self) -> Sketch | None:
        sent = [e.sketch for e in self.published if isinstance(e, SketchUpdated)]
        return sent[-1] if sent else None


def ways(sketch: Sketch) -> list[tuple]:
    """Every way as its two ends."""
    return [
        ((w.start.x, w.start.y), w.end and (w.end.x, w.end.y)) for m in sketch.maps for w in m.ways
    ]


def places(sketch: Sketch, number: int) -> list[SketchPlace]:
    return [place for m in sketch.maps for place in m.places if place.area == number]


def an_l_shaped_grain_store(areas: dict) -> None:
    """The store reaches right along its lower wall, to above the cellar."""
    areas["a3"]["region"] = [
        {"map": "old-mill-map", "x": 0.1, "y": 0.55, "w": 0.18, "h": 0.2},
        {"map": "old-mill-map", "x": 0.28, "y": 0.65, "w": 0.1, "h": 0.1},
    ]


# What it shows.


def test_an_area_entered_is_drawn_as_on_the_map_with_its_name() -> None:
    sketch = AtTheMill().enter(YARD)

    assert [(a.number, a.name, a.here) for a in sketch.areas] == [(1, "Yard", True)]
    ((place,),) = [m.places for m in sketch.maps]
    (box,) = place.boxes
    assert (box.x, box.y, box.w, box.h) == (0.0667, 0.05, 0.5333, 0.4)


def test_the_party_is_in_the_area_it_entered_last_a_known_one_included() -> None:
    mill = AtTheMill()

    there = mill.enter(YARD, MILL_ROOM)
    back = mill.enter(YARD)

    assert [(a.name, a.here) for a in there.areas] == [("Yard", False), ("Mill room", True)]
    assert [(a.name, a.here) for a in back.areas] == [("Yard", True), ("Mill room", False)]
    assert back.maps == there.maps


def test_a_way_to_an_area_not_entered_ends_at_the_edge_of_the_known_one() -> None:
    mill = AtTheMill()

    assert ways(mill.enter(YARD)) == [((0.6, 0.25), None)]
    assert ways(mill.enter(MILL_ROOM))[0] == ((0.6, 0.25), (0.6667, 0.25))


def test_an_area_the_map_shows_twice_is_drawn_twice() -> None:
    sketch = AtTheMill().enter(MILL_ROOM, LOFT)

    room, upper_half = places(sketch, 1)
    assert [[box.y for box in place.boxes] for place in (room, upper_half)] == [[0.05], [0.55]]
    # The ladder's way joins the loft where the two are side by side.
    assert ((1.0, 0.65), (0.9867, 0.65)) in ways(sketch)


def test_a_room_made_of_boxes_that_touch_is_one_place(package: Path) -> None:
    change_the_mill(package, an_l_shaped_grain_store)

    (store,) = places(AtTheMill(package).enter(GRAIN_STORE), 1)

    assert [(b.x, b.y, b.w, b.h) for b in store.boxes] == [
        (0.1333, 0.55, 0.24, 0.2),
        (0.3733, 0.65, 0.1334, 0.1),
    ]
    assert len(store.walls) == 6
    seam = [w for w in store.walls if w.start.x == w.end.x == 0.3733]
    assert [(w.start.y, w.end.y) for w in seam] == [(0.55, 0.65)]
    assert store.leads_away == [None]


def test_a_way_can_end_at_the_second_box_of_a_room(package: Path) -> None:
    change_the_mill(package, an_l_shaped_grain_store)
    mill = AtTheMill(package)
    mill.enter(GRAIN_STORE)

    mill.tools.call("reveal", {"path": TRAPDOOR})

    assert ways(mill.enter(CELLAR)) == [((0.4533, 0.75), (0.4533, 0.78))]


def test_an_area_whose_only_box_has_no_width_is_nowhere_on_the_map(package: Path) -> None:
    def no_width(areas: dict) -> None:
        areas["a1"]["region"][0]["w"] = 0

    change_the_mill(package, no_width)

    assert AtTheMill(package).enter(YARD) is None


def test_a_way_that_does_not_end_nearby_says_only_where_it_leads() -> None:
    mill = AtTheMill()

    before = mill.enter(MILL_ROOM)
    after = mill.enter(GRAIN_STORE)

    assert [place.leads_away for place in places(before, 1)] == [[None], []]
    assert [place.leads_away for place in places(after, 1)] == [[2], []]
    assert [place.leads_away for place in places(after, 2)] == [[1]]


def test_a_way_into_a_house_ends_at_the_wall_nearest_to_the_edge_of_its_yard(
    package: Path,
) -> None:
    def a_house_in_its_yard(areas: dict) -> None:
        areas["a1"]["region"] = [{"map": "old-mill-map", "x": 0, "y": 0, "w": 0.9, "h": 1}]
        areas["a2"]["region"] = [{"map": "old-mill-map", "x": 0.15, "y": 0.4, "w": 0.3, "h": 0.2}]

    change_the_mill(package, a_house_in_its_yard)

    assert ways(AtTheMill(package).enter(YARD, MILL_ROOM))[0] == ((0.0, 0.5), (0.2, 0.5))
    assert ways(AtTheMill(package).enter(MILL_ROOM, YARD))[0] == ((0.0, 0.5), (0.2, 0.5))


def test_the_proportions_are_the_ones_of_the_map(package: Path) -> None:
    maps = package / "assets" / "maps"
    (maps / "old-mill-map.png").write_bytes(png())
    entry = json.loads((maps / "old-mill-map.json").read_text())
    (maps / "old-mill-map.json").write_text(json.dumps({**entry, "file": "old-mill-map.png"}))
    (maps / "old-mill-map.svg").unlink()

    (place,) = places(AtTheMill(package).enter(YARD), 1)
    (box,) = place.boxes

    assert (box.w, box.h) == (0.4, 0.4)  # the generated image is a square


# What it must not show.


def test_neither_an_area_not_entered_nor_the_map_is_in_any_event() -> None:
    mill = AtTheMill()
    mill.enter(YARD, MILL_ROOM, GRAIN_STORE)

    told = "".join(event.model_dump_json() for event in mill.published)

    assert "Grain store" in told
    for hidden in ("Loft", "Cellar", "old-mill", "a4", "a5", "trapdoor", "ladder"):
        assert hidden not in told


def test_a_way_behind_a_secret_appears_when_the_secret_is_revealed() -> None:
    mill = AtTheMill()
    before = mill.enter(GRAIN_STORE)

    mill.tools.call("reveal", {"path": TRAPDOOR})

    assert ways(before) == []
    assert ways(mill.sketch) == [((0.3733, 0.75), None)]
    assert mill.sketch.areas == before.areas
    assert ways(mill.enter(CELLAR)) == [((0.3733, 0.75), (0.4, 0.78))]


def test_a_secret_that_hides_no_way_sends_no_sketch() -> None:
    mill = AtTheMill()
    mill.enter(CELLAR)
    mill.published.clear()

    mill.tools.call("reveal", {"path": "old-mill/a5/ledger"})

    assert mill.sketch is None


def test_without_regions_there_is_no_sketch(package: Path) -> None:
    def nowhere(areas: dict) -> None:
        for area in areas.values():
            del area["region"]

    change_the_mill(package, nowhere)
    mill = AtTheMill(package)

    assert mill.enter(YARD, MILL_ROOM) is None
    assert mill.published == []
    assert mill.state.area == MILL_ROOM


# The tool.


@pytest.mark.parametrize("path", ["old-mill/a9", "crow-creek/town-hall", TRAPDOOR, "a1"])
def test_what_is_no_area_of_the_location_is_refused(path: str) -> None:
    mill = AtTheMill()

    result = mill.tools.call("enter_area", {"path": path})

    assert result.reason.startswith(f"No area {path!r} at this location. Areas: {YARD}, ")
    assert (mill.state.entered, mill.state.area, mill.published) == ([], None, [])


# A reload, and a saved game.


def app_with(package: Path, *turns: tuple) -> FastAPI:
    written = package.parent.parent
    scene = ScriptedScene(*turns)
    return create_app(
        Path("no-build"),
        lambda system_prompt: scene,
        settings=Settings(
            adventures_dir=package.parent,
            journal_dir=written / "journal",
            saves_dir=written / "saves",
        ),
    )


async def test_the_sketch_is_the_same_after_a_reload_and_in_a_continued_game(
    package: Path,
) -> None:
    turn = (
        Call("enter_area", {"path": YARD}),
        Call("enter_area", {"path": GRAIN_STORE}),
        Call("reveal", {"path": TRAPDOOR}),
        Say("Sacks."),
    )
    first = app_with(package, turn)
    async with client(first) as http:
        start = {"adventure": "mill", "scene": "old-mill", "party": {"characters": [BRANN]}}
        assert (await http.post("/api/session", json=start)).status_code == 204
        await first.state.table.session.turns.wait()
        reloaded = first.state.table.session.events.events

    second = app_with(package)
    async with client(second) as http:
        (game,) = (await http.get("/api/start")).json()["games"]
        await http.post("/api/session/resume", json={"game": game["id"]})
        session = second.state.table.session

    def last_sketch(events) -> Sketch:
        return [event.sketch for event in events if isinstance(event, SketchUpdated)][-1]

    assert last_sketch(reloaded) == last_sketch(session.events.events)
    told = recap(session.kept.story, session.state)
    assert f"Areas the party has been in: {YARD}, {GRAIN_STORE}." in told


def test_an_area_the_adventure_no_longer_has_is_forgotten() -> None:
    mill = AtTheMill()
    mill.enter(YARD)
    mill.state.entered.append("old-mill/a9")
    mill.state.area = "old-mill/a9"

    state = restore(snapshot(mill.state), FileSystemAdventureRepository(EXAMPLE))

    assert (state.entered, state.area) == ([YARD], None)


# What the dungeon master is told.


def test_the_prompt_says_to_record_every_area_entered() -> None:
    adventure = FileSystemAdventureRepository(EXAMPLE)

    prompt = scene_prompt("en", adventure, adventure.location("old-mill"))

    assert "Each time the party goes into an area, call enter_area" in prompt


def test_every_turn_says_where_the_party_is_on_the_players_map() -> None:
    mill = AtTheMill()

    def told() -> str:
        return turn_prompt(None, [], None, (), *mill.tools.whereabouts())

    before = told()
    mill.enter(YARD)

    assert "The players' map does not show yet where the party is." in before
    assert f"On the players' map, the party is in {YARD}." in told()
    assert "map" not in turn_prompt(None, [], None).split("The party now:")[1]
