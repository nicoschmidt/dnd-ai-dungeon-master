"""The session journal (#33, ADR-0006): what a session records, and where.

The tools run against a scripted dungeon master, as at the table, and the
tests read the records they produce — in memory and in the file.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fakes import Call, Fail, Say, ScriptedDungeonMaster, seat
from table_client import app_at_table

from dungeon_master.api.app import (
    InsideRepository,
    check_outside,
    create_app,
    repository_root,
)
from dungeon_master.events.contract import DeclaredAction
from dungeon_master.journal import (
    JOURNAL_VERSION,
    Journal,
    ModelTurn,
    Rolled,
    SessionStarted,
    StateEvent,
    ToolCalled,
    journal_record_adapter,
)
from dungeon_master.orchestration.agent import TurnRecord
from dungeon_master.orchestration.session import TableSession
from dungeon_master.session.party import CharacterEntry, PartyEntry
from dungeon_master.settings import Settings
from dungeon_master.tools import schemas

pytestmark = pytest.mark.anyio

KEY = "sk-ant-api03-journal-test-key-never-to-be-written"
ACTION = DeclaredAction(text="I attack the ogre")

START_OGRE = {"opponents": [{"monster": "ogre"}]}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def brann() -> PartyEntry:
    return PartyEntry(
        characters=[
            CharacterEntry(
                name="Brann", character_class="Fighter", level=2, armour_class=16, max_hit_points=28
            )
        ]
    )


async def play(table: TableSession, action: DeclaredAction = ACTION) -> None:
    seat(table)
    table.declare_action(action)
    await table.turns.wait()


def read(path: Path) -> list:
    return [journal_record_adapter.validate_json(line) for line in path.read_text().splitlines()]


# What a turn records.


async def test_a_tool_call_is_journaled_with_its_rolls_and_the_state_it_changed() -> None:
    dungeon_master = ScriptedDungeonMaster(Call("start_encounter", START_OGRE))
    table = TableSession(dungeon_master, seed=7)
    await play(table)

    call, roll, public, hidden = table.journal.records[1:5]
    (result,) = dungeon_master.results
    assert isinstance(call, ToolCalled)
    assert (call.name, call.ok) == ("start_encounter", True)
    assert call.arguments == START_OGRE
    assert call.result == result.model_dump(mode="json")["data"]
    assert call.events == ["encounter_updated", "opponent_updated"]
    assert call.duration_ms >= 0
    assert isinstance(roll, Rolled)
    assert roll.tool_call == call.seq
    assert roll.model_dump(include=set(call.result["rolls"][0])) == call.result["rolls"][0]
    assert isinstance(public, StateEvent)
    assert (public.stream, public.event.type, public.tool_call) == (
        "table",
        "encounter_updated",
        call.seq,
    )
    assert public.event.encounter.opponents[0].name == "Ogre"
    assert isinstance(hidden, StateEvent)
    assert (hidden.stream, hidden.event.type) == ("game_master", "opponent_updated")
    assert hidden.event.opponent.current_hit_points == table.state.opponents[0].current_hit_points


async def test_a_hidden_change_is_journaled_but_never_sent_to_the_table() -> None:
    damage = {"target": schemas.OPPONENT, "amount": 10, "damage_type": "slashing"}
    table = TableSession(
        ScriptedDungeonMaster(
            Call("start_encounter", START_OGRE), Call("apply_damage", damage)
        ),
        seed=7,
    )
    await play(table)

    call = table.journal.records[-3]
    assert isinstance(call, ToolCalled) and call.name == "apply_damage"
    assert call.events == ["opponent_updated"]
    opponent = table.journal.records[call.seq]
    assert isinstance(opponent, StateEvent) and opponent.stream == "game_master"
    assert opponent.event.opponent.current_hit_points == call.result["current_hit_points"]
    table.events.close()
    sent = [event.type async for _, event in table.events.subscribe()]
    assert sent.count("encounter_updated") == 1
    assert "opponent_updated" not in sent


async def test_a_refused_call_is_journaled_too() -> None:
    table = TableSession(
        ScriptedDungeonMaster(Call("cast_fireball", {"at": "ogre"}), Call("start_encounter", {}))
    )

    await play(table)

    unknown, invalid = [r for r in table.journal.records if isinstance(r, ToolCalled)]
    assert (unknown.name, unknown.arguments, unknown.ok) == ("cast_fireball", {"at": "ogre"}, False)
    assert unknown.reason.startswith("No tool 'cast_fireball'")
    assert (invalid.name, invalid.ok, invalid.events) == ("start_encounter", False, [])
    assert "opponents" in invalid.reason


async def test_the_players_party_is_journaled_without_a_tool_call() -> None:
    table = TableSession(ScriptedDungeonMaster())

    table.enter_party(brann())

    event = table.journal.records[1]
    assert isinstance(event, StateEvent)
    assert (event.stream, event.tool_call, event.event.type) == ("table", None, "party_updated")
    assert event.event.party[0].name == "Brann"


async def test_a_turn_is_journaled_with_what_the_table_was_told() -> None:
    table = TableSession(ScriptedDungeonMaster(Say("The ogre "), Say("roars.")))

    await play(table)

    turn = table.journal.records[-1]
    assert isinstance(turn, ModelTurn)
    assert turn.action == ACTION
    assert turn.narration == "The ogre roars."
    assert turn.error is None
    assert turn.latency_ms >= 0
    # The scripted dungeon master runs on no model.
    assert turn.model is None and turn.total_cost_usd is None


async def test_a_failed_turn_is_journaled_with_its_error() -> None:
    table = TableSession(ScriptedDungeonMaster(Say("The ogre "), Fail()))

    await play(table)

    turn = table.journal.records[-1]
    assert isinstance(turn, ModelTurn)
    assert (turn.narration, turn.error) == ("The ogre ", "agent_failed")


async def test_a_turn_on_a_model_is_journaled_with_what_it_cost() -> None:
    class Costed(ScriptedDungeonMaster):
        async def take_turn(self, action, tools, story):
            self.last_turn = TurnRecord(
                model="claude-opus-5",
                credential_mode="api_key",
                agent_session_id="agent-1",
                total_cost_usd=0.0123,
                usage={"input_tokens": 1200, "output_tokens": 80},
                model_usage={"claude-opus-5": {"costUSD": 0.0123}},
                sdk_duration_ms=2100,
                sdk_is_error=False,
            )
            yield "Done."

    table = TableSession(Costed())

    await play(table)

    turn = table.journal.records[-1]
    assert isinstance(turn, ModelTurn)
    assert (turn.model, turn.credential_mode, turn.agent_session_id) == (
        "claude-opus-5",
        "api_key",
        "agent-1",
    )
    assert turn.total_cost_usd == 0.0123
    assert turn.usage == {"input_tokens": 1200, "output_tokens": 80}
    assert (turn.sdk_duration_ms, turn.sdk_is_error) == (2100, False)


# The header and the file.


def test_every_record_carries_the_header() -> None:
    start = datetime(2026, 12, 1, 19, 30, tzinfo=UTC)
    ticks = iter(range(10))
    journal = Journal("session-1", clock=lambda: start + timedelta(seconds=next(ticks)))

    first = journal.write(SessionStarted, seed=1)
    second = journal.write(StateEvent, stream="table", event={"type": "party_updated", "party": []})

    assert [(r.seq, r.at, r.session_id, r.version) for r in (first, second)] == [
        (1, start, "session-1", JOURNAL_VERSION),
        (2, start + timedelta(seconds=1), "session-1", JOURNAL_VERSION),
    ]
    assert [r.type for r in journal.records] == ["session_started", "state_event"]


async def test_the_file_holds_every_record_as_one_line_of_json(tmp_path: Path) -> None:
    table = TableSession(
        ScriptedDungeonMaster(Say("Roll."), Call("start_encounter", START_OGRE)),
        journal_dir=tmp_path,
    )
    await play(table)
    await table.close()

    (path,) = tmp_path.iterdir()
    assert path.name.endswith(f"-{table.events.session_id}.journal.jsonl")
    assert read(path) == list(table.journal.records)


def test_the_file_is_appended_to_as_it_is_written(tmp_path: Path) -> None:
    path = tmp_path / "session.journal.jsonl"
    journal = Journal("session-1", path)

    journal.write(SessionStarted, seed=1)

    # Readable before the journal is closed: a crash loses nothing written.
    assert [r.type for r in read(path)] == ["session_started"]
    journal.close()


# Credentials and the repository.


async def test_the_session_start_records_the_configuration_but_never_a_credential(
    tmp_path: Path,
) -> None:
    settings = Settings(
        credential_mode="api_key", anthropic_api_key=KEY, journal_dir=tmp_path / "journal"
    )
    app = app_at_table(tmp_path / "no-build", ScriptedDungeonMaster(), settings=settings)
    await app.state.table.session.close()

    (path,) = (tmp_path / "journal").iterdir()
    text = path.read_text()
    (start,) = read(path)
    assert isinstance(start, SessionStarted)
    assert start.seed == app.state.table.session.seed
    assert start.configuration.model_dump() == {
        "dungeon_master": "agent",
        "model": settings.model,
        "language": "de",
        "credential_mode": "api_key",
        "api_key_configured": True,
    }
    assert KEY not in text
    assert KEY not in start.model_dump_json()


async def test_a_credential_that_reaches_a_record_anyway_is_redacted_in_the_file(
    tmp_path: Path,
) -> None:
    settings = Settings(anthropic_api_key=KEY, journal_dir=tmp_path)
    dungeon_master = ScriptedDungeonMaster(Say(f"The key is {KEY}"))
    app = app_at_table(tmp_path / "no-build", dungeon_master, settings=settings)
    table = app.state.table.session

    await play(table)
    await table.close()

    (path,) = tmp_path.glob("*.journal.jsonl")
    assert KEY not in path.read_text()
    assert read(path)[-1].narration == "The key is [redacted]"


@pytest.mark.parametrize("name", ["journal_dir", "saves_dir", "portraits_dir"])
def test_the_backend_writes_nothing_inside_the_repository(tmp_path: Path, name: str) -> None:
    root = repository_root()
    assert root is not None, "the tests run from a checkout"

    with pytest.raises(InsideRepository, match=f"DM_{name.upper()}="):
        create_app(tmp_path / "no-build", settings=Settings(**{name: root / "written"}))
    with pytest.raises(InsideRepository):
        check_outside("DM_JOURNAL_DIR", root, root)
    assert not (root / "written").exists()


def test_a_journal_outside_the_repository_is_accepted(tmp_path: Path) -> None:
    journal_dir = tmp_path / "journal"
    assert check_outside("DM_JOURNAL_DIR", journal_dir, repository_root()) == journal_dir.resolve()


@pytest.mark.parametrize("name", ["journal_dir", "saves_dir", "portraits_dir"])
def test_the_default_directories_are_outside_the_repository(name: str) -> None:
    check_outside(name, Settings.model_fields[name].default, repository_root())


def test_journals_and_saved_games_are_ignored_by_git() -> None:
    ignored = (repository_root() / ".gitignore").read_text().splitlines()
    assert {"*.journal.jsonl", "*.game.json"} <= set(ignored)
