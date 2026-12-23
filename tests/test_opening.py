"""The opening: the entered party starts the first turn, and nobody has typed anything (#128).

Against a scripted dungeon master; a scene from a package is the example one
in `tests/fixtures/the-old-mill/` (original content).
"""

import asyncio
import json
from pathlib import Path

import pytest
from fakes import Call, Fail, Hold, Say, ScriptedDungeonMaster, ScriptedScene
from fastapi import FastAPI
from table_client import app_at_table, client, frames

from dungeon_master.api.app import create_app
from dungeon_master.journal import ModelTurn
from dungeon_master.orchestration.prompt import OPENING, turn_prompt
from dungeon_master.orchestration.stand_in import StandInDungeonMaster
from dungeon_master.session.party import CharacterEntry, PartyEntry, build_party
from dungeon_master.settings import Settings

pytestmark = pytest.mark.anyio

FIXTURES = Path(__file__).resolve().parent / "fixtures"
ACTION = {"text": "We go inside"}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def entry(name: str = "Brann") -> dict:
    return {
        "name": name,
        "character_class": "Fighter",
        "level": 3,
        "armour_class": 16,
        "max_hit_points": 28,
    }


async def enter(http, app: FastAPI, *names: str) -> None:
    """Confirm a party and wait for whatever turn that starts."""
    response = await http.put(
        "/api/session/party", json={"characters": [entry(name) for name in names]}
    )
    assert response.status_code == 200
    await app.state.table.session.turns.wait()


async def replay(http, app: FastAPI) -> list[dict]:
    """Every event of the session, as a page loaded now receives them."""
    await app.state.table.close()
    stream = await http.get("/api/session/stream")
    return [json.loads(frame["data"]) for frame in frames(stream.text)]


# Starting it.


async def test_the_first_party_starts_the_opening(tmp_path: Path) -> None:
    dungeon_master = ScriptedDungeonMaster(Say("Rain. "), Say("What do you do?"))
    app = app_at_table(tmp_path / "no-build", dungeon_master)

    async with client(app) as http:
        await enter(http, app, "Brann")
        events = await replay(http, app)

    assert dungeon_master.actions == [None]
    assert [e["type"] for e in events] == [
        "party_updated",
        "turn_started",
        "narration_delta",
        "narration_delta",
        "turn_finished",
    ]
    assert events[1]["action"] is None
    turn = app.state.table.session.journal.records[-1]
    assert isinstance(turn, ModelTurn)
    assert (turn.action, turn.narration) == (None, "Rain. What do you do?")


async def test_changing_the_party_later_starts_no_second_opening(tmp_path: Path) -> None:
    dungeon_master = ScriptedDungeonMaster(Say("What do you do?"))
    app = app_at_table(tmp_path / "no-build", dungeon_master)

    async with client(app) as http:
        await enter(http, app, "Brann")
        await enter(http, app, "Brann", "Mira")
        await enter(http, app)  # everyone removed, and entered once more
        await enter(http, app, "Mira")

    assert dungeon_master.actions == [None]


async def test_a_party_of_nobody_opens_nothing(tmp_path: Path) -> None:
    dungeon_master = ScriptedDungeonMaster()
    app = app_at_table(tmp_path / "no-build", dungeon_master)

    async with client(app) as http:
        await enter(http, app)
        assert dungeon_master.actions == []
        await enter(http, app, "Brann")

    assert dungeon_master.actions == [None]


async def test_the_opening_reads_the_arrival_of_a_scene(tmp_path: Path) -> None:
    scene = ScriptedScene((Call("reveal", {"path": "old-mill/arrival"}), Say("What do you do?")))
    app = create_app(
        tmp_path / "no-build",
        lambda system_prompt: scene,
        settings=Settings(adventures_dir=FIXTURES, journal_dir=tmp_path / "journal"),
    )
    app.state.table.open("the-old-mill", "old-mill")

    async with client(app) as http:
        await enter(http, app, "Brann")
        events = await replay(http, app)

    assert [e["type"] for e in events][1:] == [
        "turn_started",
        "read_aloud",
        "narration_delta",
        "turn_finished",
    ]
    assert events[2]["path"] == "old-mill/arrival"


async def test_the_stand_in_opens_too(tmp_path: Path) -> None:
    app = app_at_table(tmp_path / "no-build", StandInDungeonMaster(delay=0))

    async with client(app) as http:
        await enter(http, app, "Brann")

    assert app.state.table.session.journal.records[-1].narration.endswith("What do you do?")


# Before it, and while it runs.


async def test_an_action_before_the_party_is_refused(tmp_path: Path) -> None:
    dungeon_master = ScriptedDungeonMaster()
    app = app_at_table(tmp_path / "no-build", dungeon_master)

    async with client(app) as http:
        action = await http.post("/api/session/actions", json=ACTION)
        opening = await http.post("/api/session/opening")
        events = await replay(http, app)

    assert (action.status_code, opening.status_code) == (409, 409)
    assert action.json()["detail"] == "Enter the party first."
    assert (dungeon_master.actions, events) == ([], [])


async def test_an_action_during_the_opening_is_refused(tmp_path: Path) -> None:
    release = asyncio.Event()
    app = app_at_table(tmp_path / "no-build", ScriptedDungeonMaster(Hold(release)))

    async with client(app) as http:
        await http.put("/api/session/party", json={"characters": [entry()]})
        during = await http.post("/api/session/actions", json=ACTION)
        release.set()
        await app.state.table.session.turns.wait()
        after = await http.post("/api/session/actions", json=ACTION)
        await app.state.table.session.turns.wait()

    assert (during.status_code, after.status_code) == (409, 202)


# When it fails.


async def test_a_failed_opening_can_be_started_again_until_one_succeeds(tmp_path: Path) -> None:
    app = app_at_table(
        tmp_path / "no-build", ScriptedScene((Fail(),), (Fail(),), (Say("What do you do?"),))
    )
    turns = app.state.table.session.turns

    async with client(app) as http:
        await enter(http, app, "Brann")
        answers = []
        for _ in range(3):
            answers.append((await http.post("/api/session/opening")).status_code)
            await turns.wait()
        events = await replay(http, app)

    assert answers == [202, 202, 409]
    started = [e for e in events if e["type"] == "turn_started"]
    assert [e["action"] for e in started] == [None, None, None]
    errors = [e for e in events if e["type"] == "error"]
    assert [e["turn_id"] for e in errors] == [e["turn_id"] for e in started[:2]]


async def test_the_group_can_play_on_after_a_failed_opening(tmp_path: Path) -> None:
    app = app_at_table(tmp_path / "no-build", ScriptedScene((Fail(),), (Say("You go inside."),)))

    async with client(app) as http:
        await enter(http, app, "Brann")
        action = await http.post("/api/session/actions", json=ACTION)
        await app.state.table.session.turns.wait()
        opening = await http.post("/api/session/opening")

    assert (action.status_code, opening.status_code) == (202, 409)


# What the dungeon master is told.


def test_the_opening_is_told_as_one_and_invents_no_players_sentence() -> None:
    party = build_party(PartyEntry(characters=[CharacterEntry(**entry())]), [])

    prompt = turn_prompt(None, party, None)

    assert prompt.startswith(OPENING)
    assert "declares:" not in prompt
    assert "Brann (id brann), Fighter 3: 28/28 HP" in prompt
    for rule in (
        "First write your plan with update_plan.",
        "has an introduction, reveal all its blocks first",
        "Then, if it has an arrival with a read-aloud block that fits, reveal that one",
        "If your instructions name, by its path, a fight the game begins with, open with that",
        "Reveal nothing, except the read-aloud block of the area the fight is in",
        "Then call start_encounter with the fight's path, and end by asking every player for "
        "initiative.",
        "do not start a fight yet",
        "End by asking the group what they do.",
    ):
        assert rule in prompt, rule
