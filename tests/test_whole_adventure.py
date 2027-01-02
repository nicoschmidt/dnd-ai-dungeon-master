"""The adventure from its beginning, with several quests in one game (#190, ADR-0012).

On the example package in `tests/fixtures/the-old-mill/` (original content), against scripted
dungeon masters: `silence-the-mill` is there from the start, `the-millers-debt` once it is
completed. What the package has not, a test adds to its copy.
"""

import json
import re
from pathlib import Path

import pytest
from fakes import Call, Say
from test_quest import (
    ACCEPT,
    ADVENTURE,
    AT_THE_BOARD,
    AT_THE_MILL,
    COMPLETE,
    DEBT,
    OPENING,
    PAID,
    QUEST,
    Evening,
    anyio_backend,  # noqa: F401
    change,
    package,  # noqa: F401
)

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.journal import QuestStarted, ToolCalled
from dungeon_master.orchestration.prompt import scene_prompt, turn_prompt
from dungeon_master.session.holding import of_adventure

pytestmark = pytest.mark.anyio

OWL = {
    "id": "the-lost-owl",
    "name": "The Lost Owl",
    "giver": {"area": "crow-creek/market-square"},
    "availability": {"initial": True},
    "targets": ["crow-creek"],
    "objective": ["Bring the owl back to the school."],
}
ORCHARD = {
    "id": "orchard",
    "name": "The Orchard",
    "kind": "site",
    "travel": {"gm_notes": ["An hour along the hedge."]},
    "arrival": {"read_aloud": [{"id": "gate", "text": ["Wasps hang over the gate."]}]},
    "tables": ["orchard-talk"],
}
WASPS = {
    "id": "the-wasps",
    "name": "The Wasps",
    "giver": {"area": "crow-creek/market-square"},
    "availability": {"after": ["silence-the-mill"]},
    "targets": ["orchard"],
    "handout": "wasp-notice",
    "objective": ["Smoke the wasps out."],
}
WASP_NOTICE = {"id": "wasp-notice", "name": "A sticky notice", "text": ["Help! Wasps!"]}
TALK = {
    "id": "orchard-talk",
    "name": "Talk in the orchard",
    "dice": "1d4",
    "rows": [{"range": [1, 4], "text": ["The plums are late."]}],
}


def put(package: Path, kind: str, content: dict) -> None:
    (package / kind / f"{content['id']}.json").write_text(json.dumps(content))


def with_wasps(package: Path) -> None:
    for kind, content in (
        ("locations", ORCHARD),
        ("handouts", WASP_NOTICE),
        ("tables", TALK),
        ("quests", WASPS),
    ):
        put(package, kind, content)


def step(quest: str, state: str) -> Call:
    return Call("update_quest", {"quest_id": quest, "state": state})


def results(evening: Evening) -> list:
    """Of every tool call, in their order."""
    return [r for turn in evening.session.turns._dungeon_master.played for r in turn.results]


def now(evening: Evening) -> str:
    """The prompt the next turn would begin with."""
    tools = evening.session.tools
    return turn_prompt(None, [], None, (), *tools.whereabouts(), quests=tools.quests())


def places(evening: Evening) -> list[str]:
    return [place.id for place in evening.session.tools._context.places]


async def begin(package: Path, *turns: tuple) -> Evening:
    """Begin the adventure, then declare something for every turn after the opening."""
    evening = Evening(package, *(turns or (OPENING,)))
    assert await evening.start(quest=None) == 204
    for _ in turns[1:]:
        await evening.declare("On we go.")
    return evening


# What the dungeon master is told.


async def test_the_game_begins_with_the_adventure_and_its_open_quests(package: Path) -> None:
    evening = await begin(package)

    (prompt,) = evening.prompts
    assert (evening.session.game.whole_adventure, evening.session.game.quest) == (True, None)
    assert evening.session.location.id == "crow-creek"
    assert places(evening) == ["crow-creek", "old-mill"]
    for told in (
        "read-aloud block introduction/intro",
        "# The quests of this game",
        "## Silence the Mill (quest id silence-the-mill)",
        *QUEST.objective,
        *QUEST.reward,
        *QUEST.gm_notes,
        "several places: Crow Creek (id crow-creek), The Old Mill (id old-mill).",
        "Several quests can be accepted at the same time.",
        "Never say that something is not part of the adventure, the game or the application",
    ):
        assert told in prompt, told
    assert prompt.count(ADVENTURE.manifest().background[0]) == 1
    assert "The group chose this quest" not in prompt
    # The one that is not available yet does not exist for it.
    for hidden in (DEBT.id, DEBT.name, *DEBT.objective, *DEBT.reward):
        assert hidden not in prompt + now(evening), hidden


@pytest.mark.parametrize("plays", [{"quest": QUEST}, {"quests": [QUEST]}], ids=["one", "all"])
def test_a_task_in_the_notes_is_offered_and_one_only_mentioned_is_not(plays: dict) -> None:
    prompt = scene_prompt("en", ADVENTURE, ADVENTURE.location("crow-creek"), **plays)

    assert "can describe a task that somebody offers" in prompt
    assert "Let them offer it when the notes say so" in prompt
    assert "never call update_quest for it" in prompt
    # What the notes do not describe is still led back from.
    only_mentioned = {
        "quest": "asks for work that your notes do not describe, lead it back",
        "quests": "without saying how that is played: it is talk, and you offer none of it.",
    }
    assert only_mentioned[next(iter(plays))] in prompt


async def test_the_handout_of_a_quest_that_is_not_available_is_not_told_of(package: Path) -> None:
    with_wasps(package)

    (prompt,) = (await begin(package)).prompts

    assert "- notice-old-mill: handout, Notice on the board" in prompt
    assert "wasp-notice" not in prompt
    assert "sticky" not in prompt


def test_one_place_can_become_several() -> None:
    creek = ADVENTURE.location("crow-creek")

    prompt = scene_prompt("en", ADVENTURE, creek, quests=[QUEST])
    without = scene_prompt("en", ADVENTURE, creek, quests=[])  # So nothing can open another.

    assert "plays at one place so far, Crow Creek (id crow-creek)," in prompt
    assert "The party stays there." not in prompt
    assert "The party stays there." in without
    assert not re.search(r"\bquests?\b", without, re.IGNORECASE)


async def test_every_turn_tells_how_several_quests_stand(package: Path) -> None:
    put(package, "quests", OWL)

    evening = await begin(package, OPENING, (ACCEPT, Say("You take the notice down.")))

    told = now(evening)
    assert "- Silence the Mill (id silence-the-mill): accepted" in told
    assert "- The Lost Owl (id the-lost-owl): can be taken on; the party has not" in told


# The quests, one after the other.


async def test_a_quest_opens_the_next_and_both_are_played_in_one_game(package: Path) -> None:
    evening = await begin(
        package,
        OPENING,
        AT_THE_BOARD,
        (*AT_THE_MILL, step("the-millers-debt", "accepted")),
        PAID,
        (
            Call("travel", {"location_id": "old-mill"}),
            step("the-millers-debt", "accepted"),
            Say("Tobin sighs."),
        ),
        (
            Call("travel", {"location_id": "crow-creek"}),
            step("the-millers-debt", "completed"),
            Say("The mayor tears the paper up."),
        ),
    )

    refused = [r for r in results(evening) if not r.ok]
    assert [r.reason for r in refused] == [
        "No quest 'the-millers-debt' in this game. It plays 'silence-the-mill'."
    ]
    (opened,) = [r for r in results(evening) if "new_quests" in r.data]
    (told,) = opened.data["new_quests"]
    assert told.startswith("The Miller's Debt (quest id the-millers-debt)\nGiven by: Tobin")
    assert DEBT.objective[0] in told
    assert "Announce none of it" in opened.data["note"]
    # It plays where the game already does.
    assert "new_places" not in opened.data
    mill, debt = "Silence the Mill", "The Miller's Debt"
    assert evening.quests() == [
        [(mill, "accepted")],
        [(mill, "completed")],
        [(mill, "completed"), (debt, "accepted")],
        [(mill, "completed"), (debt, "completed")],
    ]
    # The table learns of the new quest only once it is accepted.
    sent = "".join(event.model_dump_json() for event in evening.session.events.events)
    assert DEBT.objective[0] not in sent

    records = evening.session.journal.records
    first, second = [r for r in records if isinstance(r, QuestStarted)]
    assert (first.quest, second.quest) == ("silence-the-mill", "the-millers-debt")
    completed = next(
        r for r in records if isinstance(r, ToolCalled) and r.arguments == COMPLETE.arguments
    )
    assert second.seq == completed.seq + 1


async def test_a_place_a_quest_adds_is_told_and_reached_in_the_same_session(
    package: Path,
) -> None:
    with_wasps(package)
    there = Call("travel", {"location_id": "orchard"})
    read = Call("reveal", {"path": "orchard/gate"})

    evening = await begin(
        package, OPENING, (ACCEPT, there), (COMPLETE,), (there, read, Say("Wasps."))
    )

    _, _, _, early, opened, went, read_out = results(evening)
    assert early.reason == (
        "The Orchard is not part of this game. The party can go to: old-mill."
    )
    assert len(opened.data["new_quests"]) == 2
    (place,) = opened.data["new_places"]
    assert place.startswith("# The Orchard (site, id orchard)")
    assert "The way there, after travel: An hour along the hedge." in place
    assert "Wasps hang over the gate." in place
    assert opened.data["can_be_shown_now"] == ["- wasp-notice: handout, A sticky notice"]
    assert opened.data["new_tables"] == [
        "- orchard-talk: Talk in the orchard. Only at The Orchard."
    ]
    assert (went.ok, read_out.ok) == (True, True)
    assert evening.session.location.id == "orchard"


async def test_several_quests_are_accepted_at_the_same_time(package: Path) -> None:
    put(package, "quests", OWL)
    evening = await begin(
        package,
        OPENING,
        (ACCEPT, step("the-lost-owl", "accepted"), Say("Two notices.")),
        (COMPLETE,),
    )

    mill, owl = "Silence the Mill", "The Lost Owl"
    assert evening.quests()[-2:] == [
        [(mill, "accepted"), (owl, "accepted")],
        [(mill, "completed"), (owl, "accepted")],
    ]


# A saved game.


async def test_a_saved_game_says_where_the_party_is_and_what_it_has_accepted(
    package: Path,
) -> None:
    put(package, "quests", OWL)
    both = (ACCEPT, step("the-lost-owl", "accepted"), Say("Two notices."))

    fresh = await begin(package)
    (listed,) = await fresh.games()
    assert (listed["scene"], listed["quests"]) == ("Crow Creek", [])

    await fresh.http.delete("/api/session")
    next((fresh.written / "saves").rglob("*.game.json")).unlink()
    evening = await begin(package, OPENING, both, AT_THE_MILL)
    (listed,) = await evening.games()
    assert listed["scene"] == "The Old Mill"
    assert listed["quests"] == ["Silence the Mill", "The Lost Owl"]

    await evening.http.delete("/api/session")
    later = Evening(package, (Call("travel", {"location_id": "crow-creek"}), COMPLETE))
    await later.resume()
    await later.declare("Back to the mayor.")
    (listed,) = await later.games()
    assert listed["quests"] == ["The Lost Owl"]


async def test_a_game_is_continued_with_what_it_had_opened(package: Path) -> None:
    with_wasps(package)
    evening = await begin(package, OPENING, (ACCEPT,), (COMPLETE,))

    later = Evening(package, (Call("travel", {"location_id": "orchard"}), Say("Wasps.")))
    assert await later.resume() == 204
    (prompt,) = later.prompts

    assert places(later) == places(evening) == ["crow-creek", "old-mill", "orchard"]
    for told in ("(quest id the-wasps)", "(quest id silence-the-mill)", "# The Orchard (site"):
        assert told in prompt, told
    started = [r.quest for r in later.session.journal.records if isinstance(r, QuestStarted)]
    assert started == ["silence-the-mill", "the-millers-debt", "the-wasps"]
    await later.declare("To the orchard.")
    assert later.session.location.id == "orchard"


async def test_a_quest_the_package_got_since_is_there_when_the_game_is_continued(
    package: Path,
) -> None:
    await begin(package, OPENING, (ACCEPT,), (COMPLETE,))
    with_wasps(package)

    later = Evening(package, (step("the-wasps", "accepted"), Say("Smoke, then.")))
    assert await later.resume() == 204
    await later.declare("We take the wasps on.")

    assert "orchard" in places(later)
    assert later.quests()[-1] == [("Silence the Mill", "completed"), ("The Wasps", "accepted")]


async def test_what_the_package_no_longer_has_is_dropped(
    package: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with_wasps(package)
    await begin(package, OPENING, (ACCEPT,), (COMPLETE,), (step("the-wasps", "accepted"),))
    for file in ("quests/the-wasps", "locations/orchard"):
        (package / f"{file}.json").unlink()

    later = Evening(package, (Say("The Kettle is warm."),))
    (listed,) = await later.games()
    assert (listed["problem"], listed["quests"]) == (None, [])
    assert await later.resume() == 204

    assert "Dropped what the adventure no longer has: No quest 'the-wasps'" in caplog.text
    assert later.session.state.quests == {"silence-the-mill": "completed"}
    assert places(later) == ["crow-creek", "old-mill"]


async def test_only_the_place_the_party_is_at_is_needed_to_go_on(package: Path) -> None:
    with_wasps(package)
    there = Call("travel", {"location_id": "orchard"})
    await begin(package, OPENING, (ACCEPT,), (COMPLETE,), (there, Say("Wasps.")))
    (package / "quests" / "the-wasps.json").unlink()

    # Its quest is gone, but the place is still there, and so is the party.
    later = Evening(package)
    assert [game["scene"] for game in await later.games()] == ["The Orchard"]

    (package / "locations" / "orchard.json").unlink()
    (listed,) = await later.games()
    assert (listed["problem"], listed["scene"]) == ("scene_missing", None)


def test_where_the_game_began_may_be_gone() -> None:
    holding = of_adventure(ADVENTURE, "no-longer-there", "crow-creek", {})

    assert [place.id for place in holding.places] == ["crow-creek", "old-mill"]


async def test_a_game_begun_before_goes_on_as_it_was(package: Path) -> None:
    """One from the beginning of an adventure that had no quest then has its one place."""
    evening = await begin(package, OPENING)
    (file,) = (evening.written / "saves").rglob("*.game.json")
    raw = json.loads(file.read_text())
    assert raw["version"] == 1
    assert raw["game"].pop("whole_adventure") is True
    file.write_text(json.dumps(raw))

    later = Evening(package)
    assert await later.resume() == 204

    assert places(later) == ["crow-creek"]
    assert later.session.tools.quests() == []
    creek, introduction = ADVENTURE.location("crow-creek"), ADVENTURE.manifest().introduction
    assert later.prompts == [scene_prompt("en", ADVENTURE, creek, introduction)]


async def test_a_single_quest_has_its_own_places_and_opens_no_other(package: Path) -> None:
    with_wasps(package)
    evening = Evening(package, OPENING, (ACCEPT, COMPLETE))
    await evening.start()
    await evening.declare("On we go.")

    assert places(evening) == ["crow-creek", "old-mill"]
    assert [quest.id for quest, _ in evening.session.tools.quests()] == ["silence-the-mill"]
    assert "new_quests" not in results(evening)[-1].data


async def test_an_accepted_quest_stays_when_it_can_no_longer_be_played(package: Path) -> None:
    """A package can lose what a quest needs to begin, and the party has begun it."""
    await begin(package, OPENING, (ACCEPT,))
    change(package / "quests" / "silence-the-mill.json", giver=None)
    assert FileSystemAdventureRepository(package).quest("silence-the-mill").giver is None

    later = Evening(package, (COMPLETE,))
    await later.resume()
    await later.declare("The mayor pays.")

    assert later.session.state.quests == {"silence-the-mill": "completed"}
