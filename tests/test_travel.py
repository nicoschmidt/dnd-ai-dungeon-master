"""The party travels from one place of its game to another (#155, ADR-0011).

Between Crow Creek and the Old Mill of the example package in
`tests/fixtures/the-old-mill/` (original content), against scripted dungeon
masters. Until a quest can be started (#156), the game that has both places is
made here, by patching what the places of a game are.
"""

import json
import logging
import shutil
from pathlib import Path

import pytest
from fakes import Call, FixedDice, Say, ScriptedScene
from fastapi import FastAPI
from table_client import client

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.api.app import create_app
from dungeon_master.events.contract import SketchUpdated
from dungeon_master.journal import Journal, SceneStarted
from dungeon_master.orchestration import table as table_module
from dungeon_master.orchestration.prompt import scene_prompt, turn_prompt
from dungeon_master.orchestration.session import TableSession
from dungeon_master.session.party import PartyEntry, build_party
from dungeon_master.session.state import SessionState
from dungeon_master.settings import Settings
from dungeon_master.tools.result import ToolResult
from dungeon_master.tools.toolbox import ToolBox

pytestmark = pytest.mark.anyio

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
ADVENTURE = FileSystemAdventureRepository(EXAMPLE)
CREEK, MILL = ADVENTURE.location("crow-creek"), ADVENTURE.location("old-mill")
BRANN = {
    "name": "Brann",
    "character_class": "Fighter",
    "level": 3,
    "armour_class": 16,
    "max_hit_points": 28,
}
TO_THE_MILL = Call("travel", {"location_id": "old-mill"})
BACK = Call("travel", {"location_id": "crow-creek"})


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def package(tmp_path: Path) -> Path:
    package = tmp_path / "adventures" / "mill"
    shutil.copytree(EXAMPLE, package)
    return package


@pytest.fixture
def both_places(monkeypatch: pytest.MonkeyPatch) -> None:
    """A game that begins at one place of the package has the other one too."""

    def places_of(game, adventure):
        others = sorted({"crow-creek", "old-mill"} - {game.location})
        return tuple(
            table_module.scene_to_play(adventure, id) for id in [game.location, *others]
        )

    monkeypatch.setattr(table_module, "places_of", places_of)


def seat_brann(state: SessionState) -> None:
    state.party = build_party(PartyEntry.model_validate({"characters": [BRANN]}), [])


class OnTheRoad:
    """The tools of a game that began in Crow Creek."""

    def __init__(self, *places: str, dice: tuple[int, ...] = (), package: Path = EXAMPLE) -> None:
        adventure = FileSystemAdventureRepository(package)
        self.published = []
        self.state = SessionState(location="crow-creek")
        self.journal = Journal("test")
        self.tools = ToolBox(
            self.state,
            self.published.append,
            adventure=adventure,
            dice=FixedDice(*dice),
            journal=self.journal,
            places=[adventure.location(id) for id in places or ("crow-creek", "old-mill")],
        )

    def call(self, name: str, **arguments) -> ToolResult:
        return self.tools.call(name, arguments)

    def travel(self, to: str) -> ToolResult:
        return self.call("travel", location_id=to)

    def told(self) -> str:
        return turn_prompt(None, [], None, (), *self.tools.whereabouts())

    @property
    def sketches(self) -> list[list[tuple[str, bool]]]:
        """The areas of every sketch sent, by name, and whether the party is there."""
        sent = [e.sketch for e in self.published if isinstance(e, SketchUpdated)]
        return [[(area.name, area.here) for area in sketch.areas] for sketch in sent]

    @property
    def arrivals(self) -> list[str]:
        return [r.location for r in self.journal.records if isinstance(r, SceneStarted)]


# There and back.


def test_the_party_is_at_the_place_it_travels_to_and_in_no_area_of_it() -> None:
    road = OnTheRoad()
    road.call("enter_area", path="crow-creek/town-hall")

    result = road.travel("old-mill")

    assert result.ok
    assert result.data["location"] == "old-mill"
    assert result.data["the_way"] == [
        "Half a day up the creek path.",
        "Half a day along the creek.",
    ]
    assert "has set out, and counts as being at The Old Mill" in result.data["note"]
    assert (road.state.location, road.state.area) == ("old-mill", None)
    assert road.arrivals == ["old-mill"]


def test_every_turn_says_at_which_place_the_party_is() -> None:
    road = OnTheRoad()

    before = road.told()
    road.travel("old-mill")

    assert "The party is at Crow Creek (id crow-creek)." in before
    assert "The party is at The Old Mill (id old-mill)." in road.told()
    assert "Crow Creek" not in road.told()


def test_a_known_place_is_as_it_was_and_its_block_is_not_read_twice() -> None:
    road = OnTheRoad()
    road.travel("old-mill")
    road.call("reveal", path="old-mill/arrival")
    road.call("enter_area", path="old-mill/a1")
    road.travel("crow-creek")

    result = road.travel("old-mill")

    assert result.data["already_revealed"] == ["old-mill/arrival"]
    assert result.data["areas_known"] == ["old-mill/a1"]
    again = road.call("reveal", path="old-mill/arrival")
    assert again.reason == "'old-mill/arrival' is already revealed."
    assert road.arrivals == ["old-mill", "crow-creek", "old-mill"]


def test_the_players_map_is_the_one_of_the_place_the_party_is_at() -> None:
    road = OnTheRoad()
    road.travel("old-mill")
    assert road.sketches == []

    road.call("enter_area", path="old-mill/a1")
    road.call("enter_area", path="old-mill/a2")
    road.travel("crow-creek")
    # Crow Creek has no map: entering an area there sends no sketch.
    road.call("enter_area", path="crow-creek/town-hall")
    road.travel("old-mill")

    assert road.sketches == [
        [("Yard", True)],
        [("Yard", False), ("Mill room", True)],
        [],
        [("Yard", False), ("Mill room", False)],
    ]


def test_areas_are_numbered_by_place() -> None:
    road = OnTheRoad()
    road.call("enter_area", path="crow-creek/town-hall")
    road.travel("old-mill")
    road.call("enter_area", path="old-mill/a1")

    (event,) = [e for e in road.published if isinstance(e, SketchUpdated)]
    assert [(area.number, area.name) for area in event.sketch.areas] == [(1, "Yard")]


# What is refused.


def test_travel_is_refused_to_where_the_party_is_and_to_what_is_not_there() -> None:
    road = OnTheRoad()

    assert road.travel("crow-creek").reason == "The party is at Crow Creek already."
    assert "'moon'" in road.travel("moon").reason
    assert (road.state.location, road.arrivals) == ("crow-creek", [])


def test_travel_is_refused_to_a_place_with_nothing_to_play(package: Path) -> None:
    cave = {"id": "cave", "name": "The Cave", "kind": "site"}
    (package / "locations" / "cave.json").write_text(json.dumps(cave))
    road = OnTheRoad(package=package)

    result = road.travel("cave")

    assert result.reason == "The Cave has nothing to play: no arrival and no areas."


def test_a_scene_stays_at_its_place() -> None:
    road = OnTheRoad("crow-creek")

    result = road.travel("old-mill")

    assert result.reason == (
        "The Old Mill is not part of this game. The party stays where it is."
    )
    assert road.state.location == "crow-creek"


def test_travel_is_refused_while_a_fight_is_running() -> None:
    road = OnTheRoad(dice=(10,))
    seat_brann(road.state)
    road.call("start_encounter", opponents=[{"monster": "villager", "count": 1}])

    during = road.travel("old-mill")
    road.call("end_encounter", outcome="opponent_fled")

    assert during.reason.startswith("A fight is running.")
    assert road.travel("old-mill").ok


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("reveal", {"path": "old-mill/arrival"}),
        ("reveal", {"path": "old-mill/a3/trapdoor"}),
        ("enter_area", {"path": "old-mill/a3"}),
        ("start_encounter", {"encounter": "old-mill/a3/rats"}),
        ("start_encounter", {"encounter": "old-mill/rats-on-the-path"}),
    ],
)
def test_what_belongs_to_another_place_is_refused_until_the_party_is_there(
    tool: str, arguments: dict
) -> None:
    road = OnTheRoad(dice=(1,) * 9)
    seat_brann(road.state)
    (path,) = arguments.values()

    result = road.call(tool, **arguments)
    elsewhere = OnTheRoad("crow-creek")
    seat_brann(elsewhere.state)

    assert result.reason == (
        f"{path!r} belongs to The Old Mill, and the party is at Crow Creek. "
        "It can come only after travel to 'old-mill'."
    )
    assert road.published == []
    assert not elsewhere.call(tool, **arguments).ok
    road.travel("old-mill")
    assert road.call(tool, **arguments).ok


def test_what_is_bound_to_no_place_can_be_had_anywhere() -> None:
    road = OnTheRoad()
    road.travel("old-mill")

    assert road.call("reveal", path="introduction/intro").ok
    assert road.call("reveal", path="notice-old-mill").ok
    assert road.call("introduce_person", person_id="mayor-hollin").ok


# What the dungeon master is told.


def test_the_prompt_holds_every_place_with_the_way_there_and_what_comes_on_leaving() -> None:
    prompt = scene_prompt("en", ADVENTURE, CREEK, others=[MILL])

    assert "several places: Crow Creek (id crow-creek), The Old Mill (id old-mill)." in prompt
    assert "The party stays there." not in prompt
    assert "# Crow Creek (settlement, id crow-creek)" in prompt
    assert "# The Old Mill (site, id old-mill)" in prompt
    assert "The way there, after travel: Half a day along the creek." in prompt
    assert "On the way there: Encounter old-mill/rats-on-the-path: 1 per character" in prompt
    assert "When the party leaves: If the party leaves Tobin in the cellar" in prompt
    assert "When the party leaves: Encounter old-mill/angry-villagers: 3 × Villager" in prompt
    assert "- crow-creek-rumours: Rumours in Crow Creek. Only at Crow Creek." in prompt


def test_a_scene_is_told_what_comes_on_leaving_but_not_the_way_it_has_behind_it() -> None:
    prompt = scene_prompt("en", ADVENTURE, MILL)

    assert "The scene in this session plays at one location. The party stays there." in prompt
    assert "old-mill/angry-villagers" in prompt
    assert "rats-on-the-path" not in prompt
    assert "Crow Creek (settlement" not in prompt


# At the table: the page, the game master view, and a saved game.


class Evening:
    """One run of the backend, with a script for each turn."""

    def __init__(self, package: Path, *turns: tuple) -> None:
        written = package.parent.parent
        self.prompts: list[str] = []
        scene = ScriptedScene(*turns)

        def dungeon_master(system_prompt: str) -> ScriptedScene:
            self.prompts.append(system_prompt)
            return scene

        self.app: FastAPI = create_app(
            Path("no-build"),
            dungeon_master,
            settings=Settings(
                adventures_dir=package.parent,
                journal_dir=written / "journal",
                saves_dir=written / "saves",
                language="en",
            ),
        )
        self.http = client(self.app)

    @property
    def session(self) -> TableSession:
        return self.app.state.table.session

    async def start(self) -> None:
        body = {"adventure": "mill", "scene": "crow-creek", "party": {"characters": [BRANN]}}
        assert (await self.http.post("/api/session", json=body)).status_code == 204
        await self.session.turns.wait()

    async def declare(self, text: str) -> None:
        response = await self.http.post("/api/session/actions", json={"text": text})
        assert response.status_code == 202
        await self.session.turns.wait()

    async def games(self) -> list[dict]:
        return (await self.http.get("/api/start")).json()["games"]

    async def played(self) -> str:
        return (await self.http.get("/api/session/game")).json()["scene"]

    async def resume(self) -> int:
        (game,) = await self.games()
        response = await self.http.post("/api/session/resume", json={"game": game["id"]})
        return response.status_code


AT_THE_MILL = (
    TO_THE_MILL,
    Call("reveal", {"path": "old-mill/arrival"}),
    Call("enter_area", {"path": "old-mill/a1"}),
    Say("The mill stands dark."),
)


async def test_a_saved_game_continues_where_the_party_is(package: Path, both_places) -> None:
    evening = Evening(package, (Say("Crow Creek."),), AT_THE_MILL)
    await evening.start()
    began = await evening.played()
    await evening.declare("We walk to the mill.")
    now = await evening.played()

    later = Evening(package, (BACK, Say("The village again.")))
    (listed,) = await later.games()
    assert await later.resume() == 204

    assert (began, now, listed["scene"]) == ("Crow Creek", "The Old Mill", "The Old Mill")
    state = later.session.state
    assert (state.location, state.area) == ("old-mill", "old-mill/a1")
    scenes = [r for r in later.session.journal.records if isinstance(r, SceneStarted)]
    assert [scene.location for scene in scenes] == ["old-mill"]
    assert later.prompts == evening.prompts
    (sketch,) = [e for e in later.session.events.events if isinstance(e, SketchUpdated)]
    assert [area.name for area in sketch.sketch.areas] == ["Yard"]

    await later.declare("Back to the village.")
    assert await later.played() == "Crow Creek"


async def test_a_game_saved_before_is_where_it_began(package: Path) -> None:
    evening = Evening(package, (Say("Crow Creek."),))
    await evening.start()
    (file,) = (package.parent.parent / "saves").rglob("*.game.json")
    raw = json.loads(file.read_text())
    assert raw["state"].pop("location") == "crow-creek"
    file.write_text(json.dumps(raw))

    later = Evening(package)
    (listed,) = await later.games()

    assert (listed["scene"], listed["problem"]) == ("Crow Creek", None)
    assert await later.resume() == 204
    assert later.session.state.location == "crow-creek"


async def test_a_game_at_a_place_that_is_gone_says_so(
    package: Path, monkeypatch: pytest.MonkeyPatch, both_places
) -> None:
    evening = Evening(package, (Say("Crow Creek."),), AT_THE_MILL)
    await evening.start()
    await evening.declare("We walk to the mill.")
    monkeypatch.undo()  # From now on, the game has the place it began at and no other.

    (listed,) = await Evening(package).games()

    assert (listed["scene"], listed["problem"]) == (None, "scene_missing")


async def test_a_long_system_prompt_is_warned_about(
    package: Path, both_places, monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    with caplog.at_level(logging.WARNING):
        await Evening(package, (Say("Crow Creek."),)).start()
        short = [r for r in caplog.records if "system prompt" in r.message]
        monkeypatch.setattr(table_module, "LONG_PROMPT", 1000)
        await Evening(package, (Say("Crow Creek."),)).start()

    (warning,) = [r for r in caplog.records if "system prompt" in r.message]
    assert short == []
    assert "more than 1000: the places of this game are too large" in warning.message
