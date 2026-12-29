"""Entering the party (#30): validation, ids, and the event the table receives."""

import asyncio
import json
from pathlib import Path

import pytest
from fakes import Call, Hold, ScriptedDungeonMaster, ScriptedScene, seat
from pydantic import ValidationError
from table_client import app_at_table, client, frames

from dungeon_master.events.contract import DeclaredAction
from dungeon_master.orchestration.prompt import turn_prompt
from dungeon_master.orchestration.stand_in import StandInDungeonMaster
from dungeon_master.session.party import Character, CharacterEntry, PartyEntry, build_party
from dungeon_master.session.state import Combatant, Encounter, EncounterOpponent

pytestmark = pytest.mark.anyio

OGRE = EncounterOpponent(id="ogre", name="Ogre", down=False)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def entry(name: str = "Brann", **overrides) -> dict:
    fields = {
        "name": name,
        "character_class": "Fighter",
        "level": 3,
        "armour_class": 16,
        "max_hit_points": 28,
    }
    return fields | overrides


def party(*entries: dict) -> PartyEntry:
    return PartyEntry(characters=[CharacterEntry(**e) for e in entries])


# Building the party from what was typed in.


def test_current_hit_points_default_to_the_maximum() -> None:
    [brann] = build_party(party(entry()), [])

    assert (brann.current_hit_points, brann.temporary_hit_points) == (28, 0)


def test_current_hit_points_can_be_entered() -> None:
    [brann] = build_party(party(entry(current_hit_points=17)), [])

    assert brann.current_hit_points == 17


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Brann", "brann"),
        ("Jörg Weiß", "jorg-weiss"),
        ("  Mira the Bold! ", "mira-the-bold"),
        ("李", "character-1"),
    ],
)
def test_the_id_comes_from_the_name(name: str, expected: str) -> None:
    [character] = build_party(party(entry(name)), [])

    assert character.id == expected


def test_names_that_fold_to_the_same_id_get_distinct_ids() -> None:
    ids = [c.id for c in build_party(party(entry("Jörg"), entry("Jorg!")), [])]

    assert ids == ["jorg", "jorg-2"]


def test_no_character_takes_the_id_the_tools_use_for_the_opponent() -> None:
    [character] = build_party(party(entry("Opponent")), [])

    assert character.id == "opponent-2"


def test_a_character_entered_again_keeps_its_conditions() -> None:
    before = build_party(party(entry()), [])
    before[0].conditions = ["poisoned"]

    [after] = build_party(party(entry(armour_class=18)), before)

    assert (after.armour_class, after.conditions) == (18, ["poisoned"])


@pytest.mark.parametrize(
    ("before", "after", "conditions"),
    [(0, 0, ["unconscious", "prone"]), (0, 5, ["prone"]), (3, 5, ["unconscious", "prone"])],
)
def test_coming_up_from_0_hit_points_wakes_a_character_as_healing_does(
    before: int, after: int, conditions: list[str]
) -> None:
    party_before = build_party(party(entry(current_hit_points=before)), [])
    party_before[0].conditions = ["unconscious", "prone"]

    [brann] = build_party(party(entry(current_hit_points=after)), party_before)

    assert brann.conditions == conditions


# Validation: the backend's half of "validated at both ends".


@pytest.mark.parametrize(
    "overrides",
    [
        {"current_hit_points": 29},
        {"level": 0},
        {"level": 21},
        {"max_hit_points": 0},
        {"armour_class": -1},
        {"temporary_hit_points": -1},
        {"name": "   "},
        {"character_class": ""},
        {"conditions": ["prone"]},
    ],
)
def test_an_invalid_character_is_rejected(overrides: dict) -> None:
    with pytest.raises(ValidationError):
        CharacterEntry(**entry(**overrides))


def test_two_characters_with_the_same_name_are_rejected() -> None:
    with pytest.raises(ValidationError):
        party(entry("Brann"), entry("brann"))


# Over HTTP, and on the table's stream.


def _app(tmp_path: Path, dungeon_master=None):
    return app_at_table(tmp_path / "no-build", dungeon_master or ScriptedDungeonMaster())


async def test_entering_the_party_produces_exactly_one_party_updated(tmp_path: Path) -> None:
    app = _app(tmp_path)
    table = app.state.table.session

    async with client(app) as http:
        response = await http.put(
            "/api/session/party", json={"characters": [entry(), entry("Mira", max_hit_points=9)]}
        )
        await table.turns.wait()
        await app.state.table.close()
        stream = await http.get("/api/session/stream")

    assert response.status_code == 200
    assert [c["id"] for c in response.json()] == ["brann", "mira"]
    received = frames(stream.text)
    # The first party also starts the opening (#128, tests/test_opening.py).
    assert [f["event"] for f in received] == ["party_updated", "turn_started", "turn_finished"]
    sent = [Character.model_validate(c) for c in json.loads(received[0]["data"])["party"]]
    assert sent == table.state.party


async def test_an_invalid_party_changes_nothing(tmp_path: Path) -> None:
    app = _app(tmp_path)

    async with client(app) as http:
        response = await http.put(
            "/api/session/party", json={"characters": [entry(current_hit_points=99)]}
        )

    assert response.status_code == 422
    assert app.state.table.session.state.party == []


FIXED_ORDER = {"round": 1, "turn_order": [Combatant(kind="character", id="brann", name="Brann")]}


@pytest.mark.parametrize("fight", [{}, FIXED_ORDER | {"current_turn": 0}])
async def test_the_party_is_fixed_while_a_fight_is_running(tmp_path: Path, fight: dict) -> None:
    app = _app(tmp_path)
    session = app.state.table.session
    seat(session)
    session.state.encounter = Encounter(opponents=[OGRE], **fight)

    async with client(app) as http:
        response = await http.put("/api/session/party", json={"characters": [entry(level=4)]})

    assert response.status_code == 409
    assert response.json()["detail"].startswith("A fight is running.")
    assert session.state.party[0].level == 3


async def test_the_party_can_be_changed_after_every_fight(tmp_path: Path) -> None:
    fight = (
        Call("start_encounter", {"opponents": [{"monster": "ogre", "count": 1}]}),
        Call("apply_damage", {"target": "brann", "amount": 5, "damage_type": "piercing"}),
        Call("add_condition", {"target": "brann", "condition": "poisoned"}),
        Call("end_encounter", {"outcome": "opponent_fled"}),
    )
    dungeon_master = ScriptedScene((), fight, fight)
    app = _app(tmp_path, dungeon_master)
    session = app.state.table.session
    levels = []

    async with client(app) as http:
        await http.put("/api/session/party", json={"characters": [entry()]})
        await session.turns.wait()
        for level in (4, 5):
            await http.post("/api/session/actions", json={"text": "I attack"})
            await session.turns.wait()
            now = session.state.party[0]
            raised = entry(
                level=level, max_hit_points=40, current_hit_points=now.current_hit_points
            )
            response = await http.put("/api/session/party", json={"characters": [raised]})
            assert response.status_code == 200
            [brann] = session.state.party
            levels.append((brann.level, brann.current_hit_points, brann.max_hit_points))
            assert brann.conditions == ["poisoned"]
            assert session.state.encounter.outcome == "opponent_fled"

    assert [result.ok for turn in dungeon_master.played for result in turn.results] == [True] * 8
    assert levels == [(4, 23, 40), (5, 18, 40)]


async def test_a_change_during_a_turn_is_refused_and_undoes_nothing(tmp_path: Path) -> None:
    release = asyncio.Event()
    hit = Call("apply_damage", {"target": "brann", "amount": 5, "damage_type": "fire"})
    app = _app(tmp_path, ScriptedDungeonMaster(hit, Hold(release)))
    session = app.state.table.session
    seat(session)
    healed = {"characters": [entry(current_hit_points=28)]}

    async with client(app) as http:
        await http.post("/api/session/actions", json={"text": "I walk into the fire"})
        await asyncio.sleep(0)
        during = await http.put("/api/session/party", json=healed)
        assert session.state.party[0].current_hit_points == 23
        release.set()
        await session.turns.wait()
        after = await http.put("/api/session/party", json=healed)

    assert (during.status_code, after.status_code) == (409, 200)
    assert during.json()["detail"] == "The dungeon master is still answering the last action."
    assert session.state.party[0].current_hit_points == 28


def test_the_dungeon_master_knows_the_new_values_with_the_next_action() -> None:
    before = build_party(party(entry(), entry("Mira")), [])

    after = build_party(party(entry(level=4, max_hit_points=36, current_hit_points=20)), before)
    prompt = turn_prompt(DeclaredAction(text="On we go", character_id="brann"), after, None)

    assert "Brann declares: On we go" in prompt
    assert "- Brann (id brann), Fighter 4: 20/36 HP" in prompt
    assert "Mira" not in prompt


async def test_an_action_for_a_character_not_in_the_party_is_rejected(tmp_path: Path) -> None:
    app = _app(tmp_path)
    seat(app.state.table.session)

    async with client(app) as http:
        response = await http.post(
            "/api/session/actions", json={"text": "I attack", "character_id": "nobody"}
        )

    assert response.status_code == 422


async def test_the_acting_character_reaches_the_dungeon_master(tmp_path: Path) -> None:
    app = _app(tmp_path, StandInDungeonMaster(delay=0))
    table = app.state.table.session
    seat(table)

    async with client(app) as http:
        response = await http.post(
            "/api/session/actions", json={"text": "I attack, 17", "character_id": "brann"}
        )
        await table.turns.wait()
        await app.state.table.close()
        stream = await http.get("/api/session/stream")

    assert response.status_code == 202
    narration = "".join(
        json.loads(f["data"])["text"] for f in frames(stream.text) if f["event"] == "narration_delta"
    )
    assert narration.endswith("You declared, Brann: I attack, 17")
