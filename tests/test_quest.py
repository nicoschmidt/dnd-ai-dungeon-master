"""A quest from the moment it is given to its reward (#156, ADR-0011).

`silence-the-mill` of the example package in `tests/fixtures/the-old-mill/` (original
content): given at the notice board of Crow Creek, done at the Old Mill, against scripted
dungeon masters.
"""

import json
import re
import shutil
from pathlib import Path

import pytest
from fakes import Call, FixedDice, Say, ScriptedScene
from fastapi import FastAPI
from table_client import client

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.adventure.library import quest_places
from dungeon_master.adventure.repository import UnknownContent
from dungeon_master.api.app import create_app
from dungeon_master.events.contract import QuestsUpdated
from dungeon_master.journal import Journal, QuestStarted, SceneStarted, StateEvent
from dungeon_master.orchestration.prompt import recap, scene_prompt, turn_prompt
from dungeon_master.orchestration.session import TableSession
from dungeon_master.session.party import PartyEntry, build_party
from dungeon_master.session.state import SessionState
from dungeon_master.settings import Settings
from dungeon_master.tools.result import ToolResult
from dungeon_master.tools.toolbox import ToolBox

pytestmark = pytest.mark.anyio

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
ADVENTURE = FileSystemAdventureRepository(EXAMPLE)
QUEST = ADVENTURE.quest("silence-the-mill")
DEBT = ADVENTURE.quest("the-millers-debt")
CREEK, MILL = ADVENTURE.location("crow-creek"), ADVENTURE.location("old-mill")
PARTY = {
    "characters": [
        {
            "name": "Brann",
            "character_class": "Fighter",
            "level": 3,
            "armour_class": 16,
            "max_hit_points": 28,
        }
    ]
}
ACCEPT = Call("update_quest", {"quest_id": "silence-the-mill", "state": "accepted"})
COMPLETE = Call("update_quest", {"quest_id": "silence-the-mill", "state": "completed"})


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def package(tmp_path: Path) -> Path:
    package = tmp_path / "adventures" / "mill"
    shutil.copytree(EXAMPLE, package)
    return package


def change(file: Path, **fields) -> None:
    file.write_text(json.dumps(json.loads(file.read_text()) | fields))


class Playing:
    """The tools of a game that plays the quest, or none."""

    def __init__(self, *quests, dice: tuple[int, ...] = ()) -> None:
        self.published = []
        self.state = SessionState(location="crow-creek")
        self.state.party = build_party(PartyEntry.model_validate(PARTY), [])
        self.tools = ToolBox(
            self.state,
            self.published.append,
            adventure=ADVENTURE,
            dice=FixedDice(*dice),
            journal=Journal("test"),
            places=[CREEK, MILL],
            quests=quests,
        )

    def quest(self, state: str, id: str = "silence-the-mill") -> ToolResult:
        return self.tools.call("update_quest", {"quest_id": id, "state": state})

    def told(self) -> str:
        return turn_prompt(None, [], None, quests=self.tools.quests())


# Where it plays.


def test_a_quest_plays_where_it_is_given_and_at_its_targets() -> None:
    assert [place.id for place in quest_places(ADVENTURE, QUEST)] == ["crow-creek", "old-mill"]
    # Given by an NPC, at home in the mill; its target is an area.
    assert [place.id for place in quest_places(ADVENTURE, DEBT)] == ["old-mill", "crow-creek"]


@pytest.mark.parametrize(
    ("file", "fields", "why"),
    [
        ("quests/silence-the-mill", {"giver": None}, "no place to begin"),
        ("npcs/mayor-hollin", {"home": None}, "no place to begin"),
        ("quests/silence-the-mill", {"targets": ["cave"]}, "neither an arrival nor areas"),
    ],
    ids=["no giver", "a giver without a home", "a target with nothing to play"],
)
async def test_a_quest_that_cannot_be_played_is_refused(
    package: Path, file: str, fields: dict, why: str
) -> None:
    cave = {"id": "cave", "name": "The Cave", "kind": "site"}
    (package / "locations" / "cave.json").write_text(json.dumps(cave))
    if file.startswith("npcs"):
        change(package / "quests" / "silence-the-mill.json", giver={"npc": "mayor-hollin"})
    change(package / f"{file}.json", **fields)
    adventure = FileSystemAdventureRepository(package)

    with pytest.raises(UnknownContent, match=why):
        quest_places(adventure, adventure.quest("silence-the-mill"))

    evening = Evening(package)
    assert await evening.start() == 422
    assert evening.session is None


@pytest.mark.parametrize(
    "choice",
    [
        {"quest": "no-such"},
        {"quest": "silence-the-mill", "scene": "crow-creek"},
        {"quest": "silence-the-mill", "adventure": None},
    ],
)
async def test_a_choice_that_makes_no_sense_is_refused(package: Path, choice: dict) -> None:
    evening = Evening(package)

    assert await evening.start(**choice) == 422
    assert evening.session is None


# The steps.


def test_a_quest_is_accepted_and_then_completed() -> None:
    game = Playing(QUEST)
    before = game.told()

    accepted = game.quest("accepted")
    between = game.told()
    completed = game.quest("completed")

    assert (accepted.ok, completed.ok) == (True, True)
    assert "The game is not over" in completed.data["note"]
    assert "Silence the Mill (id silence-the-mill): the party has not accepted it yet." in before
    assert "Silence the Mill (id silence-the-mill): accepted." in between
    assert "completed. The game goes on" in game.told()
    sent = [e.model_dump()["quests"] for e in game.published if isinstance(e, QuestsUpdated)]
    quest = {"id": "silence-the-mill", "name": "Silence the Mill"}
    assert sent == [[quest | {"state": "accepted"}], [quest | {"state": "completed"}]]


def test_a_step_that_does_not_follow_is_refused() -> None:
    game = Playing(QUEST)

    early = game.quest("completed")
    game.quest("accepted")
    twice = game.quest("accepted")
    game.quest("completed")
    back = game.quest("accepted")
    game.published.clear()
    again = game.quest("completed")

    assert early.reason.startswith("The party has not accepted 'Silence the Mill'.")
    assert twice.reason == "'Silence the Mill' is already accepted."
    assert back.reason == "'Silence the Mill' is completed. There is no step back from that."
    assert again.reason == "'Silence the Mill' is already completed."
    assert game.published == []
    assert not game.quest("abandoned").ok


def test_only_the_games_own_quest_has_steps() -> None:
    other = Playing(QUEST).quest("accepted", "the-millers-debt")
    none = Playing().quest("accepted")

    assert other.reason == (
        "No quest 'the-millers-debt' in this game. It plays 'silence-the-mill'."
    )
    assert none.reason == "No quest 'silence-the-mill' in this game. It was started without one."


# What the dungeon master is told.


def test_the_dungeon_master_is_told_the_quest() -> None:
    prompt = scene_prompt("en", ADVENTURE, CREEK, others=[MILL], quest=QUEST)

    for told in (
        "# The quest of this game: Silence the Mill (quest id silence-the-mill)",
        "Given at: crow-creek/market-square.",
        "Handout notice-old-mill, Notice on the board: «WANTED:",
        *QUEST.objective,
        *QUEST.reward,
        *QUEST.gm_notes,
        *ADVENTURE.manifest().background,
        "This quest is what the group came to play.",
        "lead it back within the fiction",
        "Never say that something is not part of the adventure, the game or the application",
        "several places: Crow Creek (id crow-creek), The Old Mill (id old-mill).",
    ):
        assert told in prompt, told


def test_a_giver_no_area_has_is_described_with_the_quest() -> None:
    known = scene_prompt("en", ADVENTURE, MILL, others=[CREEK], quest=DEBT)
    unknown = scene_prompt("en", ADVENTURE, CREEK, quest=DEBT)

    assert "Given by: Tobin (id miller-tobin), at old-mill/a5." in known
    assert "About: Tobin" not in known
    assert known.count("Apologises before every sentence.") == 1
    assert "About: Tobin, The miller (id miller-tobin)." in unknown
    assert unknown.count("Apologises before every sentence.") == 1


def test_a_game_without_a_quest_is_told_nothing_of_one() -> None:
    prompt = scene_prompt("en", ADVENTURE, CREEK)

    assert not re.search(r"\bquests?\b", prompt, re.IGNORECASE)
    assert ADVENTURE.manifest().background[0] not in prompt
    assert not re.search(r"\bquests?\b", Playing().told(), re.IGNORECASE)


def test_a_chance_to_talk_is_shown_and_never_explained() -> None:
    prompt = scene_prompt("en", ADVENTURE, MILL)

    assert "let the party notice that chance in the fiction before it is too late" in prompt
    assert "One that can speak says something" in prompt
    assert "call end_encounter with parley" in prompt
    assert "never what it is waiting for, what it wants" in prompt


# The opponents of a fight.


def test_a_fight_tells_what_the_stat_blocks_say_for_the_dungeon_master_alone() -> None:
    game = Playing(dice=(10, 10, 10))

    result = game.tools.call(
        "start_encounter",
        {"opponents": [{"monster": "mill-rat", "count": 2}, {"monster": "villager"}]},
    )

    assert result.data["monsters"] == {
        "mill-rat": {
            "size": "small",
            "description": [
                "A rat grown fat and bold on the miller's grain, the size of a small dog."
            ],
            "traits": {"Flour-Dusted": "Leaves white tracks wherever it runs."},
            "actions": {
                "Bite": "Melee Attack Roll: +4, reach 1.5 m. Hit: 4 (1d4 + 2) Piercing damage."
            },
        },
        "villager": {
            "size": "medium",
            "description": ["Someone who would much rather not be fighting."],
            "languages": ["Common"],
            "actions": {
                "Cudgel": "Melee Attack Roll: +2, reach 1.5 m. Hit: 2 (1d4) Bludgeoning damage."
            },
        },
    }
    assert "What monsters says is for you alone" in result.data["note"]
    assert "Flour" not in "".join(event.model_dump_json() for event in game.published)


def test_a_fight_that_is_continued_tells_it_again() -> None:
    game = Playing(dice=(10, 10))
    game.tools.call("start_encounter", {"opponents": [{"monster": "mill-rat", "count": 2}]})

    during = recap([], game.state)
    game.tools.call("end_encounter", {"outcome": "opponent_fled"})

    assert during.count("Mill Rat, for you alone: Size: small. Description: A rat grown fat") == 1
    assert "Flour-Dusted: Leaves white tracks" in during
    assert "Attacks for opponent_attack: Bite; 1 per turn." in during
    assert "for you alone" not in recap([], game.state)


# At the table.


class Evening:
    """One run of the backend, with a script for each turn."""

    def __init__(self, package: Path, *turns: tuple) -> None:
        self.written = package.parent.parent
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
                journal_dir=self.written / "journal",
                saves_dir=self.written / "saves",
                language="en",
            ),
        )
        self.http = client(self.app)

    @property
    def session(self) -> TableSession:
        return self.app.state.table.session

    async def start(self, **choice) -> int:
        body = {"adventure": "mill", "quest": "silence-the-mill", "party": PARTY} | choice
        response = await self.http.post("/api/session", json=body)
        if self.session is not None:
            await self.session.turns.wait()
        return response.status_code

    async def declare(self, text: str) -> None:
        response = await self.http.post("/api/session/actions", json={"text": text})
        assert response.status_code == 202
        await self.session.turns.wait()

    async def games(self) -> list[dict]:
        return (await self.http.get("/api/start")).json()["games"]

    async def resume(self) -> int:
        (game,) = await self.games()
        response = await self.http.post("/api/session/resume", json={"game": game["id"]})
        return response.status_code

    def quests(self) -> list[list[tuple[str, str]]]:
        """What the page was sent of quests: the name and the state, at each step."""
        sent = [e for e in self.session.events.events if isinstance(e, QuestsUpdated)]
        return [[(quest.name, quest.state) for quest in event.quests] for event in sent]


OPENING = (
    Call("reveal", {"path": "introduction/intro"}),
    Call("reveal", {"path": "crow-creek/arrival"}),
    Say("What do you do?"),
)
AT_THE_BOARD = (
    Call("enter_area", {"path": "crow-creek/market-square"}),
    Call("reveal", {"path": "notice-old-mill"}),
    ACCEPT,
    Say("You take the notice down."),
)
AT_THE_MILL = (Call("travel", {"location_id": "old-mill"}), Say("Tobin puts the lantern out."))
PAID = (Call("travel", {"location_id": "crow-creek"}), COMPLETE, Say("The mayor pays you."))
AFTERWARDS = (Say("The Kettle is warm."),)


async def test_a_quest_is_played_from_the_notice_board_to_the_reward(package: Path) -> None:
    evening = Evening(package, OPENING, AT_THE_BOARD, AT_THE_MILL, PAID, AFTERWARDS)

    assert await evening.start() == 204
    assert evening.quests() == []
    await evening.declare("We read the notices.")
    await evening.declare("We go to the mill and talk to the miller.")
    await evening.declare("We go back to the mayor.")
    await evening.declare("We sit down at the inn.")

    played = evening.session.turns._dungeon_master.played
    results = [result for turn in played for result in turn.results]
    assert all(result.ok for result in results), [result.reason for result in results]
    accepted, completed = [("Silence the Mill", "accepted")], [("Silence the Mill", "completed")]
    assert evening.quests() == [accepted, completed]
    # The game goes on: the turn after the reward ran like any other.
    assert evening.session.events.events[-1].type == "turn_finished"

    table = "".join(event.model_dump_json() for event in evening.session.events.events)
    assert "WANTED: someone brave enough" in table
    for hidden in (*QUEST.objective, *QUEST.reward, *QUEST.gm_notes):
        assert hidden not in table

    records = evening.session.journal.records
    (quest,) = [r for r in records if isinstance(r, QuestStarted)]
    assert (quest.quest, quest.name) == ("silence-the-mill", "Silence the Mill")
    assert quest.objective == list(QUEST.objective)
    assert records.index(quest) < next(
        i for i, r in enumerate(records) if isinstance(r, SceneStarted)
    )
    steps = [r for r in records if isinstance(r, StateEvent) and r.event.type == "quests_updated"]
    assert [(step.stream, step.tool_call is not None) for step in steps] == [("table", True)] * 2


async def test_the_introduction_is_told_when_the_quest_begins_where_the_adventure_does(
    package: Path,
) -> None:
    evening = Evening(package, (Say("Crow Creek."),))
    await evening.start()
    await evening.http.delete("/api/session")
    elsewhere = Evening(package, (Say("The cellar."),))
    await elsewhere.start(quest="the-millers-debt")

    assert "read-aloud block introduction/intro" in evening.prompts[0]
    assert "read-aloud block introduction/intro" not in elsewhere.prompts[0]
    assert elsewhere.session.location.id == "old-mill"


async def test_a_saved_game_keeps_its_quest_and_how_it_stands(package: Path) -> None:
    evening = Evening(package, OPENING, AT_THE_BOARD)
    await evening.start()
    await evening.declare("We read the notices.")

    later = Evening(package, AT_THE_MILL, PAID)
    assert [game["quest"] for game in await later.games()] == ["Silence the Mill"]
    assert await later.resume() == 204

    assert later.prompts == evening.prompts
    assert later.quests() == [[("Silence the Mill", "accepted")]]
    assert len([r for r in later.session.journal.records if isinstance(r, QuestStarted)]) == 1
    await later.declare("On to the mill.")
    await later.declare("Back to the mayor.")
    assert later.session.state.quests == {"silence-the-mill": "completed"}


async def test_a_game_without_a_quest_shows_nothing_of_one(package: Path) -> None:
    evening = Evening(package, (Say("Crow Creek."),))
    await evening.start(quest=None, scene="crow-creek")
    # As a game was saved before a quest could be played.
    (file,) = (evening.written / "saves").rglob("*.game.json")
    raw = json.loads(file.read_text())
    assert (raw["game"].pop("quest"), raw["state"].pop("quests")) == (None, {})
    file.write_text(json.dumps(raw))

    later = Evening(package)
    assert [game["quest"] for game in await later.games()] == [None]
    assert await later.resume() == 204

    assert evening.quests() == later.quests() == []
    assert not [r for r in later.session.journal.records if isinstance(r, QuestStarted)]
    assert [place.id for place in later.session.tools._context.places] == ["crow-creek"]


async def test_a_game_whose_quest_is_gone_says_so(package: Path) -> None:
    evening = Evening(package, OPENING, AT_THE_BOARD)
    await evening.start()
    await evening.declare("We read the notices.")
    (package / "quests" / "the-millers-debt.json").unlink()
    (package / "quests" / "silence-the-mill.json").unlink()

    later = Evening(package)
    (listed,) = await later.games()

    assert (listed["problem"], listed["quest"], listed["scene"]) == ("quest_missing", None, None)
    assert await later.resume() == 422
