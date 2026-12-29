"""The game master's stream and the table's closed list (#34, ADR-0006).

A scripted dungeon master plays a short fight with a plan; the tests read
both streams as a browser would and check what each may carry.
"""

import json
from pathlib import Path
from typing import get_args

import pytest
from fastapi import FastAPI
from fakes import Call, Say, ScriptedDungeonMaster, seat
from table_client import app_at_table, client, frames

from dungeon_master.events.contract import TableEvent
from dungeon_master.journal import journal_record_adapter
from dungeon_master.journal import schema as journal_schema
from dungeon_master.settings import Settings
from dungeon_master.tools import schemas

pytestmark = pytest.mark.anyio

# The table's stream may carry these and nothing else (ADR-0006). Adding a
# type here is a decision about what the shared screen may receive.
TABLE_EVENT_TYPES = {
    "turn_started",
    "narration_delta",
    "turn_finished",
    "party_updated",
    "encounter_updated",
    "people_updated",  # only people the dungeon master introduced (#132)
    "quests_updated",  # only a quest's name and how it stands (#156)
    "sketch_updated",  # only areas the party entered, and ways it knows (#84)
    "read_aloud",  # only a block the dungeon master revealed (#116)
    "shown",  # only a handout or a players' image the dungeon master showed (#131)
    "error",
    "no_session",  # nothing about any session: that none is running (#129)
    "not_saved",  # that the game could not be saved, and nothing of it (#67)
}

FIGHT = ScriptedDungeonMaster(
    Say("The ogre "),
    Call("update_plan", {"plan": "Let the ogre bargain first."}),
    Call("start_encounter", {"opponents": [{"monster": "ogre"}]}),
    Call("apply_damage", {"target": schemas.OPPONENT, "amount": 9, "damage_type": "slashing"}),
    Call("add_condition", {"target": schemas.OPPONENT, "condition": "prone"}),
    Call("update_plan", {"plan": "The ogre gets up and attacks Brann."}),
    Say("falls."),
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def app_with(tmp_path: Path, dungeon_master=None, **settings) -> FastAPI:
    return app_at_table(
        tmp_path / "no-build",
        dungeon_master or ScriptedDungeonMaster(*FIGHT.steps),
        settings=Settings(journal_dir=tmp_path / "journal", **settings),
    )


async def play_fight(app: FastAPI) -> None:
    seat(app.state.table.session)
    async with client(app) as http:
        response = await http.post("/api/session/actions", json={"text": "I attack, 17"})
        assert response.status_code == 202
        await app.state.table.session.turns.wait()


async def read_stream(app: FastAPI, path: str, last_event_id: str | None = None):
    """Close the table so the stream ends, then read it from the start or after an id."""
    await app.state.table.close()
    headers = {"Last-Event-ID": last_event_id} if last_event_id else {}
    async with client(app) as http:
        return await http.get(path, headers=headers)


# The table's stream.


def test_the_table_contract_has_exactly_the_closed_list() -> None:
    (union, _) = get_args(TableEvent)
    contract = {model.model_fields["type"].default for model in get_args(union)}

    assert contract == TABLE_EVENT_TYPES


async def test_the_table_stream_carries_nothing_off_its_list(tmp_path: Path) -> None:
    app = app_with(tmp_path)
    await play_fight(app)
    opponent = app.state.table.session.state.opponents[0]

    stream = await read_stream(app, "/api/session/stream")

    assert {frame["event"] for frame in frames(stream.text)} <= TABLE_EVENT_TYPES
    # The fight changed the opponent and the plan; neither reached the table.
    assert f'"current_hit_points":{opponent.current_hit_points}' not in stream.text
    assert "prone" not in stream.text
    assert "bargain" not in stream.text


# The game master's stream.


async def test_the_game_master_stream_is_the_journal_from_its_start(tmp_path: Path) -> None:
    app = app_with(tmp_path)
    await play_fight(app)
    table = app.state.table.session

    stream = await read_stream(app, "/api/gm/stream")

    sent = frames(stream.text)
    records = [journal_record_adapter.validate_json(frame["data"]) for frame in sent]
    assert records == list(table.journal.records)
    assert [frame["event"] for frame in sent] == [record.type for record in records]
    assert [frame["id"] for frame in sent] == [
        f"{table.events.session_id}:{record.seq}" for record in records
    ]


async def test_the_game_master_stream_carries_the_hidden_state(tmp_path: Path) -> None:
    app = app_with(tmp_path)
    await play_fight(app)

    stream = await read_stream(app, "/api/gm/stream")

    records = [json.loads(frame["data"]) for frame in frames(stream.text)]
    plans = [r["plan"] for r in records if r["type"] == "plan_update"]
    assert plans == ["Let the ogre bargain first.", "The ogre gets up and attacks Brann."]
    opponent = [
        r["event"]["opponent"]
        for r in records
        if r["type"] == "state_event" and r["event"]["type"] == "opponent_updated"
    ][-1]
    assert opponent["name"] == "Ogre"
    assert opponent["armour_class"] == app.state.table.session.state.opponents[0].monster.armour_class
    assert opponent["current_hit_points"] == opponent["max_hit_points"] - 9
    assert opponent["conditions"] == ["prone"]
    rolls = [r for r in records if r["type"] == "roll"]
    assert [r["purpose"] for r in rolls] == ["Ogre: initiative"]
    (turn,) = [r for r in records if r["type"] == "model_turn"]
    assert turn["narration"] == "The ogre falls."


async def test_the_game_master_stream_resumes_after_the_last_record_seen(tmp_path: Path) -> None:
    app = app_with(tmp_path)
    await play_fight(app)
    table = app.state.table.session
    seen = f"{table.events.session_id}:5"

    stream = await read_stream(app, "/api/gm/stream", last_event_id=seen)

    assert [int(frame["id"].split(":")[1]) for frame in frames(stream.text)] == list(
        range(6, len(table.journal.records) + 1)
    )


async def test_a_credential_switch_reaches_the_game_master_stream(tmp_path: Path) -> None:
    app = app_with(tmp_path, anthropic_api_key="sk-ant-api03-test-only")

    async with client(app) as http:
        response = await http.put("/api/session/credentials", json={"mode": "api_key"})
    stream = await read_stream(app, "/api/gm/stream")

    assert response.status_code == 200
    records = [json.loads(frame["data"]) for frame in frames(stream.text)]
    assert records[0]["configuration"]["credential_mode"] == "subscription"
    assert records[-1]["type"] == "credential_switch"
    assert records[-1]["credential_mode"] == "api_key"
    assert "sk-ant-api03-test-only" not in stream.text


async def test_a_refused_switch_is_not_journaled(tmp_path: Path) -> None:
    app = app_with(tmp_path)

    async with client(app) as http:
        response = await http.put("/api/session/credentials", json={"mode": "api_key"})

    assert response.status_code == 422
    assert [r.type for r in app.state.table.session.journal.records] == ["session_started"]


# The switch.


async def test_the_view_says_whether_it_is_on(tmp_path: Path) -> None:
    async with client(app_with(tmp_path)) as http:
        on = await http.get("/api/gm/view")
    async with client(app_with(tmp_path, game_master_view=False)) as http:
        off = await http.get("/api/gm/view")

    assert on.json() == {"enabled": True}
    assert off.json() == {"enabled": False}


async def test_switched_off_the_stream_sends_nothing(tmp_path: Path) -> None:
    app = app_with(tmp_path, game_master_view=False)
    await play_fight(app)

    stream = await read_stream(app, "/api/gm/stream")

    assert stream.status_code == 404
    assert "DM_GAME_MASTER_VIEW" in stream.json()["detail"]
    # The journal is still written.
    assert len(list((tmp_path / "journal").glob("*.journal.jsonl"))) == 1


# The page.


async def test_the_game_master_view_is_served_by_the_client(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>client</title>")
    app = app_at_table(dist, ScriptedDungeonMaster(), settings=Settings(journal_dir=tmp_path / "j"))

    async with client(app) as http:
        page = await http.get("/gm")
        await app.state.table.close()

    assert page.status_code == 200
    assert "client" in page.text


def test_the_committed_journal_schema_is_current() -> None:
    committed = journal_schema.DEFAULT_OUTPUT

    assert committed.is_file() and committed.read_text() == journal_schema.render(), (
        f"{committed.name} is stale. Run `python -m dungeon_master.journal.schema`, "
        "then `npm run contract` in client/."
    )
