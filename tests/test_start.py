"""The start screen's half of the backend: what can be played, starting it, leaving it (#129).

On the example package in `tests/fixtures/the-old-mill/` (original content),
against scripted dungeon masters.
"""

import asyncio
import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from fakes import Call, Hold, Say, ScriptedDungeonMaster
from fastapi import FastAPI
from pydantic import ValidationError
from table_client import client, frames

from dungeon_master.adventure.builtin import iteration_001_repository
from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.api.app import create_app
from dungeon_master.orchestration.prompt import fight_prompt, scene_prompt
from dungeon_master.settings import Settings

pytestmark = pytest.mark.anyio

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
ADVENTURE = FileSystemAdventureRepository(EXAMPLE)

BRANN = {
    "name": "Brann",
    "character_class": "Fighter",
    "level": 3,
    "armour_class": 16,
    "max_hit_points": 28,
    "current_hit_points": None,
    "temporary_hit_points": 0,
}
PARTY = {"characters": [BRANN]}
MILL = {"adventure": "mill", "party": PARTY}

LISTED = {
    "id": "mill",
    "title": "The Old Mill",
    "from_beginning": True,
    "quests": [
        # Its target, the mill, says for which levels it is; the town of the other does not.
        {"id": "silence-the-mill", "name": "Silence the Mill", "levels": {"min": 1, "max": 2}},
        {"id": "the-millers-debt", "name": "The Miller's Debt", "levels": None},
    ],
    "scenes": [
        {"id": "crow-creek", "name": "Crow Creek", "fights": []},
        {
            "id": "old-mill",
            "name": ADVENTURE.location("old-mill").name,
            "fights": [
                {
                    "encounter": "old-mill/rats-on-the-path",
                    "place": "on_the_way",
                    "area": None,
                    "opponents": ["Mill Rat"],
                },
                {
                    "encounter": "old-mill/angry-villagers",
                    "place": "leaving",
                    "area": None,
                    "opponents": ["Villager"],
                },
                {
                    "encounter": "old-mill/a1/dough",
                    "place": "area",
                    "area": "Yard",
                    "opponents": ["Old Dough"],
                },
                {
                    "encounter": "old-mill/a3/rats",
                    "place": "area",
                    "area": "Grain store",
                    "opponents": ["Mill Rat"],
                },
                {
                    "encounter": "old-mill/a4/nest",
                    "place": "area",
                    "area": "Loft",
                    "opponents": ["Mill Rat", "Rat Keeper"],
                },
            ],
        },
    ],
}

WITHOUT_QUESTS = LISTED | {"quests": []}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def adventures(tmp_path: Path) -> Path:
    """A directory with one adventure in it, laid out as `<adventure>/package/`."""
    directory = tmp_path / "adventures"
    shutil.copytree(EXAMPLE, directory / "mill" / "package")
    return directory


class Cast:
    """Makes a scripted dungeon master for each session, and keeps it with its prompt."""

    def __init__(self, *steps) -> None:
        self.steps = steps
        self.prompts: list[str] = []
        self.dungeon_masters: list[ScriptedDungeonMaster] = []

    def __call__(self, system_prompt: str) -> ScriptedDungeonMaster:
        self.prompts.append(system_prompt)
        self.dungeon_masters.append(ScriptedDungeonMaster(*self.steps))
        return self.dungeon_masters[-1]


def app_with(adventures: Path | None, cast: Callable | None = None) -> FastAPI:
    where = {}
    if adventures is not None:
        written = adventures.parent
        where = {"journal_dir": written / "journal", "saves_dir": written / "saves"}
    settings = Settings(adventures_dir=adventures, language="en", **where)
    return create_app(Path("no-build"), cast or Cast(), settings=settings)


def change(file: Path, **fields) -> None:
    file.write_text(json.dumps({**json.loads(file.read_text()), **fields}))


def without_quests(package: Path) -> None:
    for file in (package / "quests").glob("*.json"):
        file.unlink()


async def listed(app: FastAPI) -> list[dict]:
    async with client(app) as http:
        return (await http.get("/api/start")).json()["adventures"]


# What there is to play.


async def test_the_list_holds_titles_and_names_and_no_other_text(adventures: Path) -> None:
    async with client(app_with(adventures)) as http:
        response = await http.get("/api/start")

    assert response.json() == {"games": [], "adventures": [LISTED], "party": None}


async def test_a_package_can_sit_directly_in_the_directory(adventures: Path) -> None:
    shutil.copytree(EXAMPLE, adventures / "another-mill")
    (adventures / "notes").mkdir()
    (adventures / "README.md").write_text("Not an adventure.")

    assert [a["id"] for a in await listed(app_with(adventures))] == ["another-mill", "mill"]


async def test_without_a_directory_there_is_only_the_built_in_fight() -> None:
    assert await listed(app_with(None)) == []


def test_a_directory_that_is_not_there_stops_the_start(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="adventures_dir"):
        Settings(adventures_dir=tmp_path / "nowhere")


async def test_a_location_without_an_arrival_or_areas_is_not_offered(adventures: Path) -> None:
    location = adventures / "mill" / "package" / "locations" / "ruin.json"
    location.write_text(json.dumps({"id": "ruin", "name": "Ruin", "kind": "site"}))

    assert await listed(app_with(adventures)) == [LISTED]


async def test_the_beginning_is_offered_without_a_quest_too(adventures: Path) -> None:
    without_quests(adventures / "mill" / "package")

    assert await listed(app_with(adventures)) == [WITHOUT_QUESTS]


async def test_the_quests_available_from_the_start_come_first(adventures: Path) -> None:
    quests = adventures / "mill" / "package" / "quests"
    change(quests / "silence-the-mill.json", availability={"after": ["the-millers-debt"]})
    change(quests / "the-millers-debt.json", availability={"initial": True})

    [mill] = await listed(app_with(adventures))

    assert [quest["id"] for quest in mill["quests"]] == ["the-millers-debt", "silence-the-mill"]


@pytest.mark.parametrize(
    ("file", "fields"),
    [
        ("quests/silence-the-mill", {"giver": None}),
        ("quests/silence-the-mill", {"giver": {"npc": "mayor-hollin"}}),
        ("quests/silence-the-mill", {"targets": ["old-mill", "ruin"]}),
    ],
    ids=["no giver", "a giver at a place with nothing to play", "such a target"],
)
async def test_a_quest_that_cannot_be_played_is_not_offered(
    adventures: Path, file: str, fields: dict
) -> None:
    package = adventures / "mill" / "package"
    ruin = {"id": "ruin", "name": "Ruin", "kind": "site"}
    (package / "locations" / "ruin.json").write_text(json.dumps(ruin))
    change(package / "npcs" / "mayor-hollin.json", home="ruin")
    change(package / f"{file}.json", **fields)

    [mill] = await listed(app_with(adventures))

    assert [quest["id"] for quest in mill["quests"]] == ["the-millers-debt"]


async def test_a_quests_levels_span_those_of_all_its_targets(adventures: Path) -> None:
    package = adventures / "mill" / "package"
    change(package / "locations" / "crow-creek.json", levels={"min": 3, "max": 4})
    change(package / "quests" / "silence-the-mill.json", targets=["old-mill/a3", "crow-creek"])

    [mill] = await listed(app_with(adventures))

    assert mill["quests"][0]["levels"] == {"min": 1, "max": 4}


async def test_the_beginning_is_not_offered_when_its_location_holds_nothing(
    adventures: Path,
) -> None:
    package = adventures / "mill" / "package"
    without_quests(package)
    location = package / "locations" / "ruin.json"
    location.write_text(json.dumps({"id": "ruin", "name": "Ruin", "kind": "site"}))
    change(package / "adventure.json", start="ruin")
    app = app_with(adventures)

    assert await listed(app) == [{**WITHOUT_QUESTS, "from_beginning": False}]
    async with client(app) as http:
        beginning = await http.post("/api/session", json=MILL)
        scene = await http.post("/api/session", json={**MILL, "scene": "ruin"})
    assert (beginning.status_code, scene.status_code) == (422, 422)
    assert app.state.table.session is None


async def test_a_broken_package_is_listed_and_spoils_nothing_else(
    adventures: Path, caplog: pytest.LogCaptureFixture
) -> None:
    shutil.copytree(EXAMPLE, adventures / "broken")
    change(adventures / "broken" / "npcs" / "miller-tobin.json", stat_block="commoner")
    shutil.copytree(EXAMPLE, adventures / "unreadable")
    (adventures / "unreadable" / "adventure.json").write_text("{")
    app = app_with(adventures)

    unplayable = {"from_beginning": False, "quests": [], "scenes": []}
    assert await listed(app) == [
        {"id": "broken", "title": "The Old Mill", **unplayable},
        LISTED,
        {"id": "unreadable", "title": "unreadable", **unplayable},
    ]
    assert "npcs/miller-tobin.json: stat_block: no monster 'commoner'" in caplog.text
    async with client(app) as http:
        broken = await http.post("/api/session", json={**MILL, "adventure": "broken"})
        valid = await http.post("/api/session", json=MILL)
    assert (broken.status_code, valid.status_code) == (422, 204)
    assert broken.json() == {"detail": "That cannot be played."}


# Starting a session.


@pytest.mark.parametrize(
    ("choice", "prompt"),
    [
        ({"adventure": None}, fight_prompt("en", iteration_001_repository())),
        (
            {"adventure": "mill"},
            scene_prompt(
                "en",
                ADVENTURE,
                ADVENTURE.location("crow-creek"),
                ADVENTURE.manifest().introduction,
                others=[ADVENTURE.location("old-mill")],
                quests=[ADVENTURE.quest("silence-the-mill")],
            ),
        ),
        (
            {"adventure": "mill", "scene": "crow-creek"},
            scene_prompt("en", ADVENTURE, ADVENTURE.location("crow-creek")),
        ),
        (
            {"adventure": "mill", "scene": "old-mill", "encounter": "old-mill/a3/rats"},
            scene_prompt(
                "en", ADVENTURE, ADVENTURE.location("old-mill"), encounter="old-mill/a3/rats"
            ),
        ),
    ],
    ids=["the built-in fight", "from the beginning", "a scene", "a fight"],
)
async def test_the_group_plays_what_it_chose(adventures: Path, choice: dict, prompt: str) -> None:
    cast = Cast(Say("What do you do?"))
    app = app_with(adventures, cast)

    async with client(app) as http:
        response = await http.post("/api/session", json={**choice, "party": PARTY})
        await app.state.table.session.turns.wait()

    assert response.status_code == 204
    assert cast.prompts == [prompt]
    assert cast.dungeon_masters[0].actions == [None]
    assert [c.name for c in app.state.table.session.state.party] == ["Brann"]


@pytest.mark.parametrize(
    ("encounter", "opponents"),
    [
        ("old-mill/rats-on-the-path", ["Mill Rat 1", "Mill Rat 2", "Mill Rat 3"]),
        ("old-mill/a3/rats", ["Mill Rat 1", "Mill Rat 2"]),
        ("old-mill/angry-villagers", ["Villager 1", "Villager 2", "Villager 3"]),
    ],
)
async def test_a_chosen_fight_begins_with_its_opponents_counted_for_the_party(
    adventures: Path, encounter: str, opponents: list[str]
) -> None:
    cast = Cast(
        Say("Something moves."),
        Call("start_encounter", {"encounter": encounter}),
        Say("Roll for initiative!"),
    )
    app = app_with(adventures, cast)
    two = {"characters": [BRANN, {**BRANN, "name": "Mira"}]}

    async with client(app) as http:
        await http.post(
            "/api/session",
            json={**MILL, "scene": "old-mill", "encounter": encounter, "party": two},
        )
        session = app.state.table.session
        await session.turns.wait()
        await app.state.table.close()
        stream = await http.get("/api/session/stream")

    assert f"The game begins with a fight the group chose: {encounter}," in cast.prompts[0]
    assert [opponent.name for opponent in session.state.opponents] == opponents
    # Nothing of the location reaches the table by starting this way.
    assert "read_aloud" not in {frame["event"] for frame in frames(stream.text)}
    assert session.state.revealed == []


async def test_the_introduction_can_be_read_before_the_arrival(adventures: Path) -> None:
    paths = ["introduction/intro", "crow-creek/arrival"]
    app = app_with(adventures, Cast(*(Call("reveal", {"path": path}) for path in paths)))

    async with client(app) as http:
        await http.post("/api/session", json=MILL)
        await app.state.table.session.turns.wait()
        await app.state.table.close()
        stream = await http.get("/api/session/stream")

    read = [json.loads(f["data"]) for f in frames(stream.text) if f["event"] == "read_aloud"]
    assert [block["path"] for block in read] == paths
    assert read[0]["text"] == list(ADVENTURE.manifest().introduction[0].text)


@pytest.mark.parametrize(
    "choice",
    [
        {"adventure": "no-such", "party": PARTY},
        {"adventure": "../mill", "party": PARTY},
        {"adventure": "mill", "scene": "no-such", "party": PARTY},
        {"adventure": "mill", "scene": "old-mill", "encounter": "old-mill/a3", "party": PARTY},
        {
            "adventure": "mill",
            "scene": "crow-creek",
            "encounter": "old-mill/a3/rats",
            "party": PARTY,
        },
        {"adventure": "mill", "encounter": "old-mill/a3/rats", "party": PARTY},
        {"adventure": "mill", "party": {"characters": []}},
    ],
)
async def test_what_cannot_be_played_starts_nothing(adventures: Path, choice: dict) -> None:
    app = app_with(adventures)

    async with client(app) as http:
        response = await http.post("/api/session", json=choice)

    assert response.status_code == 422
    assert app.state.table.session is None
    assert not (adventures.parent / "journal").exists()
    assert not (adventures.parent / "saves").exists()


async def test_a_running_session_is_left_before_another_starts(adventures: Path) -> None:
    app = app_with(adventures)

    async with client(app) as http:
        await http.post("/api/session", json=MILL)
        running = app.state.table.session
        refused = await http.post("/api/session", json={"party": PARTY})

    assert refused.status_code == 409
    assert app.state.table.session is running


async def test_the_party_entered_last_is_offered_for_the_next_session() -> None:
    mira = {**BRANN, "name": "Mira"}
    app = app_with(None)

    async with client(app) as http:
        await http.post("/api/session", json={"party": PARTY})
        await app.state.table.session.turns.wait()
        await http.put("/api/session/party", json={"characters": [BRANN, mira]})
        await http.delete("/api/session")
        start = await http.get("/api/start")

    assert start.json()["party"] == {
        "characters": [{**character, "portrait": None} for character in (BRANN, mira)]
    }


# The next session.


async def test_a_second_session_starts_with_nothing_of_the_first(adventures: Path) -> None:
    cast = Cast(
        Call("reveal", {"path": "old-mill/arrival"}),
        Call("update_plan", {"plan": "Let the rats come."}),
        Call("start_encounter", {"encounter": "old-mill/a3/rats"}),
        Say("The rats are everywhere."),
    )
    app = app_with(adventures, cast)
    table = app.state.table

    async with client(app) as http:
        await http.post("/api/session", json={**MILL, "scene": "old-mill"})
        first = table.session
        await first.turns.wait()
        assert first.state.encounter is not None
        await http.delete("/api/session")
        cast.steps = ()
        await http.post("/api/session", json={"party": PARTY})
        second = table.session
        await second.turns.wait()
        await table.close()
        stream = await http.get("/api/session/stream")

    assert [f["event"] for f in frames(stream.text)] == [
        "party_updated",
        "turn_started",
        "turn_finished",
    ]
    assert (second.state.encounter, second.state.plan, second.state.revealed) == (None, None, [])
    assert cast.prompts[1] == fight_prompt("en", iteration_001_repository())
    assert cast.dungeon_masters[0] is not cast.dungeon_masters[1]
    assert first.events.session_id != second.events.session_id
    first_file, second_file = first.journal.path, second.journal.path
    assert len({first_file, second_file}) == 2
    assert "rats" in first_file.read_text()
    assert "rats" not in second_file.read_text()


async def test_open_pages_follow_into_the_next_session(adventures: Path) -> None:
    app = app_with(adventures)
    table = app.state.table

    async with client(app) as http:
        streams = [
            asyncio.create_task(http.get(path))
            for path in ("/api/session/stream", "/api/gm/stream")
        ]
        await asyncio.sleep(0.01)
        ids = []
        for choice in ({"party": PARTY}, MILL):
            await http.post("/api/session", json=choice)
            ids.append(table.session.events.session_id)
            await table.session.turns.wait()
            await asyncio.sleep(0.01)
            await http.delete("/api/session")
            await asyncio.sleep(0.01)
        await table.close()
        page, view = [frames((await stream).text) for stream in streams]

    def sessions(sent: list[dict]) -> list[str]:
        """The session of each frame, without repetitions."""
        of = [frame["id"].split(":")[0] for frame in sent]
        return [id for i, id in enumerate(of) if i == 0 or of[i - 1] != id]

    assert sessions(page) == ["none", ids[0], "none", ids[1], "none"]
    assert {f["event"] for f in page if f["id"].startswith("none:")} == {"no_session"}
    assert sessions(view) == ids
    assert view[0]["event"] == "session_started"


async def test_leaving_stops_a_running_turn() -> None:
    app = app_with(None, Cast(Hold(asyncio.Event())))

    async with client(app) as http:
        await http.post("/api/session", json={"party": PARTY})
        session = app.state.table.session
        left = await http.delete("/api/session")

    assert left.status_code == 204
    assert not session.turns.busy
    assert app.state.table.session is None


# While none is running.


async def test_without_a_session_a_page_is_told_so_and_nothing_can_be_played() -> None:
    app = app_with(None)

    async with client(app) as http:
        answers = [
            await http.post("/api/session/actions", json={"text": "We go in"}),
            await http.post("/api/session/opening"),
            await http.put("/api/session/party", json=PARTY),
        ]
        left = await http.delete("/api/session")
        await app.state.table.close()
        stream = await http.get(
            "/api/session/stream", headers={"Last-Event-ID": "an-earlier-session:7"}
        )

    assert [a.status_code for a in answers] == [409, 409, 409]
    assert answers[0].json() == {"detail": "No session is running."}
    assert left.status_code == 204
    assert [f["event"] for f in frames(stream.text)] == ["no_session"]


async def test_the_credentials_can_be_switched_before_a_session_starts() -> None:
    settings = Settings(anthropic_api_key="sk-ant-api03-test-only")
    app = create_app(Path("no-build"), Cast(), settings=settings)

    async with client(app) as http:
        switched = await http.put("/api/session/credentials", json={"mode": "api_key"})
        await http.post("/api/session", json={"party": PARTY})

    assert switched.json()["mode"] == "api_key"
    started = app.state.table.session.journal.records[0]
    assert started.configuration.credential_mode == "api_key"
