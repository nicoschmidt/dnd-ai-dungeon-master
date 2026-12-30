"""Saving a game, by itself and under a name, and opening it later (#67, #135, ADR-0009).

"Later" is another application on the same directories: nothing of the first
one's memory is left, as after stopping the backend. On the example package in
`tests/fixtures/the-old-mill/` (original content), against scripted dungeon
masters.
"""

import asyncio
import json
import shutil
from copy import deepcopy
from pathlib import Path

import pytest
from fakes import Call, Fail, Hold, Say, ScriptedScene
from fastapi import FastAPI
from table_client import client, frames

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.api.app import create_app
from dungeon_master.events.contract import DeclaredAction
from dungeon_master.events.story import story
from dungeon_master.orchestration.prompt import recap, turn_prompt
from dungeon_master.orchestration.session import TableSession
from dungeon_master.saves import SAVE_VERSION, SavedGame, SavedGames, own_save, restore
from dungeon_master.settings import Settings

pytestmark = pytest.mark.anyio

FIXTURES = Path(__file__).resolve().parent / "fixtures"
EXAMPLE = FIXTURES / "the-old-mill"
ADVENTURE = FileSystemAdventureRepository(EXAMPLE)

BRANN = {
    "name": "Brann",
    "character_class": "Fighter",
    "level": 3,
    "armour_class": 16,
    "max_hit_points": 28,
}
START = {
    "adventure": "the-old-mill",
    "scene": "old-mill",
    "party": {"characters": [BRANN]},
}

MOVED_AWAY = {"id": "moved-away", "known_as": None}

OPENING = (Call("reveal", {"path": "old-mill/arrival"}), Say("What do "), Say("you do?"))
# Everything a state can hold: a plan, a secret, conditions and a fight under way.
FIGHT = (
    Call("update_plan", {"plan": "Tobin is in the cellar. The rats come first."}),
    Say("You heave the sacks aside. "),
    Call("reveal", {"path": "old-mill/a3/trapdoor"}),
    Call("start_encounter", {"opponents": [{"monster": "mill-rat", "count": 2}]}),
    Call("record_initiative", {"character_id": "brann", "total": 25, "dexterity_modifier": 2}),
    Call("apply_damage", {"target": "mill-rat-1", "amount": 1, "damage_type": "slashing"}),
    Call("add_condition", {"target": "mill-rat-2", "condition": "prone"}),
    Call("apply_damage", {"target": "brann", "amount": 5, "damage_type": "piercing"}),
    Call("add_condition", {"target": "brann", "condition": "poisoned"}),
    Say("Two rats!"),
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def adventures(tmp_path: Path) -> Path:
    directory = tmp_path / "adventures"
    shutil.copytree(EXAMPLE, directory / "the-old-mill")
    return directory


class Evening:
    """One run of the backend, with a script for each turn."""

    def __init__(self, adventures: Path, *turns: tuple, **configured) -> None:
        self.dungeon_master = ScriptedScene(*turns)
        written = adventures.parent
        settings = Settings(
            adventures_dir=adventures,
            language="en",
            **{
                "journal_dir": written / "journal",
                "saves_dir": written / "saves",
                **configured,
            },
        )
        self.app: FastAPI = create_app(
            Path("no-build"), lambda system_prompt: self.dungeon_master, settings=settings
        )
        self.http = client(self.app)

    @property
    def session(self) -> TableSession:
        return self.app.state.table.session

    async def start(self, **choice) -> None:
        assert (await self.http.post("/api/session", json=START | choice)).status_code == 204
        await self.session.turns.wait()

    async def declare(self, text: str, character_id: str | None = None) -> None:
        action = {"text": text, "character_id": character_id}
        response = await self.http.post("/api/session/actions", json=action)
        assert response.status_code == 202
        await self.session.turns.wait()

    async def games(self) -> list[dict]:
        return (await self.http.get("/api/start")).json()["games"]

    async def save_as(self, name: str, **choice) -> int:
        response = await self.http.post("/api/session/save", json={"name": name} | choice)
        return response.status_code

    async def resume(self, id: str | None = None) -> int:
        id = id or (await self.games())[0]["id"]
        response = await self.http.post("/api/session/resume", json={"game": id})
        if self.session is not None:
            await self.session.turns.wait()
        return response.status_code


def told(session: TableSession) -> list:
    return story(session.events.events)


def own(evening: Evening) -> str:
    return own_save(evening.session.game.id)


def file_of(evening: Evening, adventures: Path) -> Path:
    return adventures.parent / "saves" / f"{own(evening)}.game.json"


def change(file: Path, edit) -> None:
    raw = json.loads(file.read_text())
    edit(raw)
    file.write_text(json.dumps(raw))


# Continuing.


async def test_a_game_continues_in_the_middle_of_a_fight(adventures: Path) -> None:
    first = Evening(adventures, OPENING, FIGHT)
    await first.start()
    await first.declare("We move the sacks")
    before = first.session
    assert before.state.encounter.round == 1
    assert before.state.opponents[0].current_hit_points < before.state.opponents[1].current_hit_points

    second = Evening(adventures, (Say("The rats hiss."),))
    assert await second.resume() == 204

    after = second.session
    assert after.state == before.state
    assert told(after) == told(before)
    assert after.game == before.game
    assert after.events.session_id != before.events.session_id
    assert after.seed != before.seed
    # The fight goes on by the rules, against the opponents as they were.
    assert after.tools.call("end_turn", {}).ok


async def test_a_game_continues_between_two_turns(adventures: Path) -> None:
    first = Evening(adventures, OPENING, (Say("The door creaks."),))
    await first.start()
    await first.declare("We go in")

    second = Evening(adventures, (Say("It is dark."),))
    await second.resume()

    assert second.session.state == first.session.state
    assert told(second.session) == told(first.session)
    # Nobody opened the scene again, and the next action finds the story told.
    turns = second.dungeon_master.played
    assert turns == []
    await second.declare("We look around")
    (turn,) = second.dungeon_master.played
    assert turn.actions == [DeclaredAction(text="We look around")]
    assert turn.stories == [told(first.session)]


async def test_the_page_builds_the_game_from_the_stream(adventures: Path) -> None:
    first = Evening(adventures, OPENING, FIGHT)
    await first.start()
    await first.declare("We move the sacks")
    second = Evening(adventures)
    await second.resume()
    await second.app.state.table.close()

    stream = frames((await second.http.get("/api/session/stream")).text)

    assert [frame["event"] for frame in stream] == [
        *("turn_started", "read_aloud", "narration_delta", "turn_finished"),
        *("turn_started", "narration_delta", "read_aloud", "narration_delta", "turn_finished"),
        *("party_updated", "encounter_updated"),
    ]
    party, encounter = (json.loads(frame["data"]) for frame in stream[-2:])
    assert (party["party"][0]["current_hit_points"], party["party"][0]["conditions"]) == (
        23,
        ["poisoned"],
    )
    assert encounter["encounter"]["round"] == 1


async def test_the_journal_names_the_game_and_restates_the_hidden_state(adventures: Path) -> None:
    first = Evening(adventures, OPENING, FIGHT)
    await first.start()
    await first.declare("We move the sacks")
    second = Evening(adventures)
    await second.resume()

    started, scene, *state = second.session.journal.records

    assert (started.game, started.resumed) == (first.session.game.id, True)
    assert not first.session.journal.records[0].resumed
    assert scene.type == "scene_started"
    assert [r.event.type if r.type == "state_event" else r.type for r in state] == [
        "party_updated",
        "encounter_updated",
        "opponent_updated",
        "opponent_updated",
        "revealed",
        "plan_update",
    ]
    assert all(record.tool_call is None for record in state)
    assert state[4].event.paths == first.session.state.revealed
    assert first.session.journal.path != second.session.journal.path


async def test_a_turn_cut_off_by_a_stop_is_not_in_the_game(adventures: Path) -> None:
    first = Evening(adventures, OPENING, (*FIGHT, Hold(asyncio.Event())))
    await first.start()
    opened = told(first.session)
    await first.http.post("/api/session/actions", json={"text": "We move the sacks"})
    await asyncio.sleep(0.01)
    assert first.session.state.encounter is not None

    second = Evening(adventures)
    await second.resume()

    assert told(second.session) == opened
    assert second.session.state.encounter is None
    assert second.session.state.revealed == ["old-mill/arrival"]
    await first.http.delete("/api/session")
    assert (await second.games())[0]["problem"] is None
    third = Evening(adventures)
    await third.resume()
    assert told(third.session) == opened


async def test_a_game_stopped_in_its_opening_still_has_it_to_come(adventures: Path) -> None:
    first = Evening(adventures, (Hold(asyncio.Event()),))
    await first.http.post("/api/session", json=START)

    second = Evening(adventures, OPENING)
    await second.resume()

    assert second.dungeon_master.played[0].actions == [None]
    assert second.session.state.revealed == ["old-mill/arrival"]
    await first.http.delete("/api/session")


async def test_a_failed_opening_can_still_be_started_again(adventures: Path) -> None:
    first = Evening(adventures, (Fail(),))
    await first.start()

    second = Evening(adventures, OPENING)
    await second.resume()
    again = await second.http.post("/api/session/opening")
    await second.session.turns.wait()

    assert second.dungeon_master.played[0].actions == [None]
    assert again.status_code == 202


async def test_leaving_a_game_keeps_it_and_it_goes_on_saving_itself(adventures: Path) -> None:
    evening = Evening(adventures, OPENING, (Say("One."),), OPENING, (Say("Two."),))
    await evening.start()
    await evening.declare("First")
    left, id = evening.session.game, own(evening)
    await evening.http.delete("/api/session")
    await evening.start(adventure=None, scene=None)
    await evening.http.delete("/api/session")

    assert len(await evening.games()) == 2
    await evening.resume(id)
    await evening.declare("Second")

    games = await evening.games()
    assert [game["id"] for game in games][0] == id
    assert len(games) == 2
    saved = SavedGames(adventures.parent / "saves").read(id)
    assert saved.story == told(evening.session)
    assert saved.game == left


async def test_an_opponent_that_left_the_fight_stays_away_in_a_continued_game(
    adventures: Path,
) -> None:
    leaves = (Call("opponent_leaves", {"opponent_id": "mill-rat-2"}), Say("It is gone."))
    first = Evening(adventures, OPENING, FIGHT, leaves)
    await first.start()
    await first.declare("We move the sacks")
    await first.declare("We let it run")

    second = Evening(adventures)
    await second.resume()

    state = second.session.state
    assert [o.left for o in state.opponents] == [False, True]
    assert [o.left for o in state.encounter.opponents] == [False, True]


async def test_in_a_fight_saved_before_one_could_leave_nobody_has(adventures: Path) -> None:
    first = Evening(adventures, OPENING, FIGHT)
    await first.start()
    await first.declare("We move the sacks")

    def older(raw: dict) -> None:
        for opponent in (*raw["state"]["opponents"], *raw["state"]["encounter"]["opponents"]):
            del opponent["left"]

    change(file_of(first, adventures), older)
    second = Evening(adventures)

    assert await second.resume() == 204
    assert second.session.state == first.session.state


async def test_a_changed_party_is_saved(adventures: Path) -> None:
    first = Evening(adventures, OPENING)
    await first.start()
    party = {"characters": [BRANN, BRANN | {"name": "Mira"}]}
    await first.http.put("/api/session/party", json=party)

    assert (await Evening(adventures).games())[0]["party"] == ["Brann", "Mira"]


async def test_who_left_after_a_fight_stays_in_the_story_of_a_continued_game(
    adventures: Path,
) -> None:
    mira = BRANN | {"name": "Mira"}
    fight = (
        Call("start_encounter", {"opponents": [{"monster": "mill-rat", "count": 1}]}),
        Call("record_initiative", {"character_id": "brann", "total": 9, "dexterity_modifier": 2}),
        Call("record_initiative", {"character_id": "mira", "total": 8, "dexterity_modifier": 2}),
        Call("end_encounter", {"outcome": "opponent_fled"}),
        Say("It is gone."),
    )
    first = Evening(adventures, OPENING, fight, (Say("You go on."),))
    await first.start(party={"characters": [BRANN, mira]})
    await first.declare("I chase it", "mira")
    levelled = BRANN | {"level": 4, "max_hit_points": 36, "current_hit_points": 28}
    changed = await first.http.put("/api/session/party", json={"characters": [levelled]})
    await first.declare("On we go", "brann")

    second = Evening(adventures, (Say("The mill is quiet."),))
    resumed = await second.resume()
    await second.declare("We listen")
    state = second.session.state

    assert (changed.status_code, resumed) == (200, 204)
    [brann] = state.party
    assert (brann.level, brann.current_hit_points, brann.max_hit_points) == (4, 28, 36)
    assert state.encounter.outcome == "opponent_fled"
    assert [c.name for c in state.encounter.turn_order if c.id == "mira"] == ["Mira"]
    told_again = recap(told(second.session), state)
    assert "Mira declares: I chase it" in told_again
    assert "Brann declares: On we go" in told_again
    assert "The fight that is running" not in told_again


async def test_a_game_saved_before_the_story_had_names_gets_them_from_its_party(
    adventures: Path,
) -> None:
    first = Evening(adventures, OPENING, (Say("It creaks."),))
    await first.start()
    await first.declare("I open the door", "brann")

    def older(raw: dict) -> None:
        for event in raw["story"]:
            event.pop("speaker", None)

    change(file_of(first, adventures), older)
    second = Evening(adventures)
    await second.resume()

    assert told(second.session) == told(first.session)
    await second.http.put("/api/session/party", json={"characters": [BRANN | {"name": "Mira"}]})
    kept = SavedGame.model_validate_json(file_of(second, adventures).read_text())
    assert [e.speaker for e in kept.story if e.type == "turn_started"] == [None, "Brann"]


async def test_the_introduction_belongs_to_the_game(adventures: Path) -> None:
    prompts = []
    first = Evening(adventures, OPENING)
    await first.start(scene=None)
    second = Evening(adventures)
    second.app.state.table._dungeon_master = lambda prompt: prompts.append(prompt)
    await second.resume()

    assert "introduction/intro" in prompts[0]


async def test_a_file_copied_into_the_directory_is_a_game_of_its_own(adventures: Path) -> None:
    first = Evening(adventures, OPENING)
    await first.start()
    original = file_of(first, adventures)
    text = original.read_text()
    shutil.copy(original, original.with_name("before the cellar.game.json"))

    second = Evening(adventures, (Say("It is dark."),))
    assert await second.resume("autosave/before the cellar") == 204
    await second.declare("We go in")

    assert original.read_text() == text
    assert original.with_name("before the cellar.game.json").read_text() != text


# Saving under a name, and opening any game at any time.


async def test_a_named_save_is_a_moment_to_go_back_to(adventures: Path) -> None:
    on = (Say("On."),)
    evening = Evening(adventures, OPENING, FIGHT, on, on, on)
    await evening.start()
    await evening.declare("We move the sacks")
    left, then, moment = own(evening), told(evening.session), deepcopy(evening.session.state)
    assert await evening.save_as("Before the rats") == 204
    file = adventures.parent / "saves" / "Before the rats.game.json"
    text = file.read_text()
    await evening.declare("We wait")
    after = told(evening.session)

    # Twice, and each time a game of its own, from the same moment.
    opened = []
    for _ in range(2):
        assert await evening.resume("Before the rats") == 204
        assert told(evening.session) == then
        assert evening.session.state == moment
        opened.append(own(evening))
        await evening.declare("We fight")

    assert file.read_text() == text
    assert len({left, *opened}) == 3
    assert {game["id"] for game in await evening.games()} == {"Before the rats", left, *opened}
    assert await evening.resume(left) == 204
    assert told(evening.session) == after


async def test_opening_a_game_from_a_running_one_moves_every_page(adventures: Path) -> None:
    evening = Evening(adventures, OPENING, OPENING)
    await evening.start(adventure=None, scene=None)
    first = own(evening)
    await evening.http.delete("/api/session")
    await evening.start()
    table, left = evening.app.state.table, evening.session
    sessions = table.sessions()
    assert await anext(sessions) is left

    assert await evening.resume(first) == 204

    # A page's subscription to the game that was left ends, and the next one follows.
    assert [event.type async for _, event in left.events.subscribe(None)]
    assert await anext(sessions) is evening.session
    assert own(evening) == first


async def test_no_game_is_opened_in_the_middle_of_a_turn(adventures: Path) -> None:
    go_on = asyncio.Event()
    evening = Evening(adventures, OPENING, (Say("You go"), Hold(go_on), Say(" in.")))
    await evening.start()
    opened = told(evening.session)
    await evening.http.post("/api/session/actions", json={"text": "We go in"})
    await asyncio.sleep(0.01)
    running = evening.session

    request = {"game": own(evening)}
    refused = await evening.http.post("/api/session/resume", json=request)
    # What is saved in the meantime is the last finished turn.
    assert await evening.save_as("Outside") == 204
    go_on.set()
    await running.turns.wait()

    assert refused.status_code == 409
    assert evening.session is running
    assert SavedGames(adventures.parent / "saves").read("Outside").story == opened
    assert len(told(running)) > len(opened)


async def test_a_game_that_cannot_be_opened_leaves_the_running_one_alone(adventures: Path) -> None:
    evening = Evening(adventures, OPENING)
    await evening.start()
    running = evening.session
    (adventures.parent / "saves" / "Broken.game.json").write_text("{")

    assert await evening.resume("Broken") == 422
    assert evening.session is running


async def test_a_name_in_use_is_replaced_only_when_asked(adventures: Path) -> None:
    evening = Evening(adventures, OPENING, (Say("On."),))
    await evening.start()
    assert await evening.save_as("Friday") == 204
    file = adventures.parent / "saves" / "Friday.game.json"
    before = file.read_text()
    await evening.declare("We go in")

    assert await evening.save_as("Friday") == 409
    assert file.read_text() == before
    assert await evening.save_as("Friday", replace=True) == 204
    assert SavedGames(file.parent).read("Friday").story == told(evening.session)


@pytest.mark.parametrize(
    "name",
    ["", " ", "a ", ".hidden", "..", "../out", "autosave/x", "a\\b", "a:b", "why?", "a\nb"]
    + ["ü" * 101],
)
async def test_a_name_that_no_file_can_have_is_refused(adventures: Path, name: str) -> None:
    evening = Evening(adventures, OPENING)
    await evening.start()
    before = {path for path in adventures.parent.rglob("*")}

    assert await evening.save_as(name) == 422
    assert {path for path in adventures.parent.rglob("*")} == before


async def test_a_name_may_be_a_sentence(adventures: Path) -> None:
    evening = Evening(adventures, OPENING)
    await evening.start()
    name = "Übermut – vor der Tür, Abend 2.5"

    assert await evening.save_as(name) == 204
    assert name in [game["name"] for game in await evening.games()]


async def test_a_named_save_that_cannot_be_written_says_so(
    adventures: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (adventures.parent / "in-the-way").write_text("a file, not a directory")
    evening = Evening(adventures, OPENING, saves_dir=adventures.parent / "in-the-way")
    await evening.start()

    assert await evening.save_as("Friday") == 500
    assert "could not be saved as 'Friday'" in caplog.text


async def test_what_is_played_is_named_for_the_suggestion(adventures: Path) -> None:
    evening = Evening(adventures, OPENING, OPENING)
    assert (await evening.http.get("/api/session/game")).status_code == 409
    assert await evening.save_as("Nothing") == 409

    await evening.start()
    scene = ADVENTURE.location("old-mill").name
    played = {"adventure": "The Old Mill", "scene": scene}
    assert (await evening.http.get("/api/session/game")).json() == played
    await evening.http.delete("/api/session")
    await evening.start(adventure=None, scene=None)
    played = {"adventure": None, "scene": None}
    assert (await evening.http.get("/api/session/game")).json() == played


# When a game cannot be saved.


async def test_a_game_that_cannot_be_saved_goes_on_and_says_so(
    adventures: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (adventures.parent / "in-the-way").write_text("a file, not a directory")
    evening = Evening(
        adventures, OPENING, (Say("On."),), saves_dir=adventures.parent / "in-the-way"
    )
    await evening.start()
    await evening.declare("We go in")

    sent = [event.type for event in evening.session.events.events]
    assert sent.count("not_saved") == 3  # the party, the opening, the action
    assert sent[-2:] == ["turn_finished", "not_saved"]
    assert "could not be saved" in caplog.text


async def test_no_credential_reaches_a_saved_game(adventures: Path) -> None:
    key = "sk-ant-api03-saves-test-key"
    evening = Evening(adventures, (Say(f"The key is {key}"),), anthropic_api_key=key)
    await evening.start()

    text = file_of(evening, adventures).read_text()
    assert "The key is [redacted]" in text


# The list.


async def test_the_list_holds_what_the_table_may_know(adventures: Path) -> None:
    first = Evening(adventures, OPENING, FIGHT)
    await first.start()
    await first.declare("We move the sacks")

    (game,) = await Evening(adventures).games()

    assert game.pop("last_played")
    assert game == {
        "id": own(first),
        "name": None,
        "adventure": "The Old Mill",
        "quest": None,
        "scene": ADVENTURE.location("old-mill").name,
        "party": ["Brann"],
        "problem": None,
    }


async def test_named_and_copied_games_are_in_the_list_at_once(adventures: Path) -> None:
    evening = Evening(adventures, OPENING, FIGHT)
    await evening.start()
    await evening.declare("We move the sacks")
    await evening.save_as("Friday")
    saves = adventures.parent / "saves"
    shutil.copy(saves / "Friday.game.json", saves / "From elsewhere.game.json")

    games = {game["name"]: game for game in await evening.games()}

    assert set(games) == {None, "Friday", "From elsewhere"}
    about = [{k: v for k, v in g.items() if k not in ("id", "name")} for g in games.values()]
    assert about[0] == about[1] == about[2]
    # As for a game's own save: nothing of what is behind the screen.
    assert set(about[0]) == {"adventure", "quest", "scene", "party", "last_played", "problem"}


async def test_a_game_that_began_with_a_fight_is_continued_as_one(adventures: Path) -> None:
    first = Evening(adventures, (Fail(),))
    await first.start(encounter="old-mill/a3/rats")

    second = Evening(adventures, (Say("Something moves."),))

    assert await second.resume() == 204
    assert second.session.game.encounter == "old-mill/a3/rats"


async def test_the_last_played_game_comes_first(adventures: Path) -> None:
    evening = Evening(adventures, OPENING, OPENING)
    ids = []
    for _ in range(2):
        await evening.start()
        ids.append(own(evening))
        await evening.http.delete("/api/session")

    assert [game["id"] for game in await evening.games()] == ids[::-1]


def _another_scene(raw: dict) -> None:
    raw["game"]["location"] = "no-longer-there"


def _other_monsters(raw: dict) -> None:
    for opponent in raw["state"]["opponents"]:
        opponent["monster"] = "no-longer-there"


@pytest.mark.parametrize(
    ("damage_file", "damage_package", "problem"),
    [
        (lambda file: file.write_text("{"), None, "unreadable"),
        (lambda file: change(file, lambda raw: raw.pop("state")), None, "unreadable"),
        (lambda file: file.write_text("[]"), None, "unreadable"),
        (
            lambda file: change(file, lambda raw: raw.update(version=SAVE_VERSION + 1)),
            None,
            "newer_version",
        ),
        (None, lambda package: shutil.rmtree(package), "adventure_missing"),
        (
            None,
            lambda package: (package / "monsters" / "villager.json").unlink(),
            "adventure_refused",
        ),
        (lambda file: change(file, _another_scene), None, "scene_missing"),
        (lambda file: change(file, _other_monsters), None, "monster_missing"),
    ],
    ids=[
        "not JSON",
        "a part missing",
        "not a game",
        "from a newer version",
        "adventure missing",
        "adventure refused",
        "scene missing",
        "monster missing",
    ],
)
async def test_a_game_that_cannot_be_continued_says_why_and_spoils_nothing_else(
    adventures: Path, damage_file, damage_package, problem: str
) -> None:
    first = Evening(adventures, OPENING, OPENING, FIGHT)
    await first.start(adventure=None, scene=None)
    good = own(first)
    await first.http.delete("/api/session")
    await first.start()
    await first.declare("We move the sacks")
    bad = own(first)
    if damage_file:
        damage_file(file_of(first, adventures))
    if damage_package:
        damage_package(adventures / "the-old-mill")

    second = Evening(adventures)
    games = {game["id"]: game["problem"] for game in await second.games()}

    assert games == {good: None, bad: problem}
    assert await second.resume(bad) == 422
    assert second.session is None
    assert await second.resume(good) == 204


async def test_what_is_over_may_be_gone_from_the_adventure(
    adventures: Path, caplog: pytest.LogCaptureFixture
) -> None:
    over = (Call("end_encounter", {"outcome": "opponent_fled"}), Say("Silence."))
    first = Evening(adventures, OPENING, FIGHT, over)
    await first.start()
    await first.declare("We move the sacks")
    await first.declare("We drive them out")
    assert first.session.state.encounter.outcome == "opponent_fled"
    change(file_of(first, adventures), _other_monsters)
    change(
        file_of(first, adventures),
        lambda raw: raw["state"]["revealed"].append("old-mill/no-longer-there"),
    )
    change(file_of(first, adventures), lambda raw: raw["state"]["people"].append(MOVED_AWAY))

    second = Evening(adventures)

    assert await second.resume() == 204
    assert second.session.state.opponents == []
    assert second.session.state.revealed == first.session.state.revealed
    assert second.session.state.people == []
    assert told(second.session) == told(first.session)
    assert "Dropped what the adventure no longer has: No path" in caplog.text


@pytest.mark.parametrize("id", ["no-such", "../../adventures/the-old-mill/adventure"])
async def test_only_a_listed_game_can_be_continued(adventures: Path, id: str) -> None:
    assert await Evening(adventures).resume(id) == 422


# What the dungeon master is told.


async def test_the_recap_holds_the_story_and_everything_behind_the_screen(
    adventures: Path,
) -> None:
    evening = Evening(adventures, OPENING, FIGHT, (Fail(),))
    await evening.start()
    await evening.declare("We move the sacks")
    await evening.declare("I hit it, 17")
    state = evening.session.state
    rat = state.opponents[0]

    # As the agent of a continued game gets it: the recap, then the turn's own prompt.
    turn = turn_prompt(
        DeclaredAction(text="Again"), state.party, state.encounter, opponents=state.opponents
    )
    prompt = f"{recap(told(evening.session), state)}\n\n{turn}"

    arrival = ADVENTURE.location("old-mill").arrival.read_aloud[0].text[0]
    in_order = [
        "[You open the scene.]",
        f"Read aloud, old-mill/arrival: «{arrival}»",
        "You: What do you do?",
        "The table declares: We move the sacks",
        "You: You heave the sacks aside.",
        "Read aloud, old-mill/a3/trapdoor/found:",
        "You: Two rats!",
        "The table declares: I hit it, 17",
        "[This turn broke off here.]",
        "Your plan: Tobin is in the cellar. The rats come first.",
        "Already revealed: old-mill/arrival, old-mill/a3/trapdoor, old-mill/a3/trapdoor/found.",
        "Turn order: Brann, Mill Rat",
        "The opponents, 2 of 2 still standing.",
        f"- Mill Rat 1 (id mill-rat-1): standing, {rat.current_hit_points}/"
        f"{rat.monster.hit_points} HP",
        "Round 1, Brann's turn.",
    ]
    places = [prompt.find(text) for text in in_order]
    assert -1 not in places, in_order[places.index(-1)]
    assert places == sorted(places)
    assert prompt.count("(id mill-rat-1)") == 1


# The format.


def test_a_saved_game_of_every_version_can_be_read() -> None:
    """Add the next version's file beside the others; never change one that is there."""
    saves = sorted((FIXTURES / "saves").glob("v*.json"))

    assert [file.stem for file in saves] == [f"v{n}" for n in range(1, SAVE_VERSION + 1)]
    for file in saves:
        saved = SavedGame.model_validate_json(file.read_text())
        state = restore(saved.state, ADVENTURE)
        assert (state.party[0].name, state.encounter.round) == ("Brann", 1)
        assert len(state.opponents) == 2
        assert saved.story[0].type == "turn_started"
