"""Playing a scene from an adventure package (#116, ADR-0002, ADR-0003).

On the example package in `tests/fixtures/the-old-mill/` (original content).
No test calls a model: the scene is played by a scripted dungeon master, and
the agent's system prompt is read from the adapter.
"""

import json
import shutil
from pathlib import Path

import pytest
from fakes import Call, Say, ScriptedScene, seat

from dungeon_master.adventure.builtin import iteration_001_repository
from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.adventure.package import PackageRefused
from dungeon_master.adventure.paths import nested
from dungeon_master.adventure.repository import UnknownContent
from dungeon_master.api.app import create_app, open_adventure
from dungeon_master.events.contract import DeclaredAction
from dungeon_master.orchestration.prompt import fight_prompt, scene_prompt
from dungeon_master.orchestration.session import TableSession
from dungeon_master.settings import Settings

pytestmark = pytest.mark.anyio

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
ADVENTURE = FileSystemAdventureRepository(EXAMPLE)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


# What is played.


def test_without_a_package_the_built_in_fight_is_played() -> None:
    play = open_adventure(Settings(language="en"))

    assert play.system_prompt == fight_prompt("en", iteration_001_repository())
    assert play.adventure.encounter_setup("iteration-001").opponent_id == "ogre"
    assert play.location is None


def test_a_package_plays_at_the_manifests_start_unless_a_location_is_named() -> None:
    at_start = open_adventure(Settings(adventure_dir=EXAMPLE))
    at_the_mill = open_adventure(Settings(adventure_dir=EXAMPLE, location="old-mill"))

    assert ADVENTURE.manifest().start == "crow-creek"
    assert at_start.system_prompt == scene_prompt(
        "de", ADVENTURE, ADVENTURE.location("crow-creek")
    )
    assert at_the_mill.system_prompt == scene_prompt(
        "de", ADVENTURE, ADVENTURE.location("old-mill")
    )
    assert at_the_mill.location == ADVENTURE.location("old-mill")


def test_a_package_that_does_not_validate_is_refused_naming_the_findings(
    tmp_path: Path,
) -> None:
    package = tmp_path / "the-old-mill"
    shutil.copytree(EXAMPLE, package)
    npc = package / "npcs" / "miller-tobin.json"
    npc.write_text(json.dumps({**json.loads(npc.read_text()), "stat_block": "commoner"}))

    with pytest.raises(PackageRefused) as refused:
        create_app(tmp_path / "no-build", settings=Settings(adventure_dir=package))

    assert "npcs/miller-tobin.json: stat_block: no monster 'commoner'" in str(refused.value)


def test_an_unknown_location_is_refused_naming_the_known_ones() -> None:
    with pytest.raises(UnknownContent, match="No location 'old-barn'.*crow-creek, old-mill"):
        open_adventure(Settings(adventure_dir=EXAMPLE, location="old-barn"))


def test_the_agent_is_told_the_scene(tmp_path: Path) -> None:
    settings = Settings(adventure_dir=EXAMPLE, location="old-mill", agent_dir=tmp_path / "agent")

    app = create_app(tmp_path / "no-build", settings=settings)

    told = app.state.session.turns._dungeon_master._system_prompt
    assert told == scene_prompt("de", ADVENTURE, ADVENTURE.location("old-mill"))


# What the dungeon master is told.


def content(location_id: str) -> list[str]:
    """The prose of a location and of the people in its areas."""
    location = ADVENTURE.location(location_id)
    texts = [*location.overview, *(n for f in location.features for n in f.gm_notes)]
    if location.arrival:
        texts += location.arrival.gm_notes
    texts += [n for e in location.exits for n in e.gm_notes]
    for item in nested(location):
        match item.kind:
            case "read-aloud block":
                texts += item.item.text
            case "area":
                texts += item.item.gm_notes
                texts += [n for f in item.item.features for n in f.gm_notes]
                texts += [t for treasure in item.item.treasure for t in treasure.text]
            case "secret":
                texts += item.item.gm_notes
            case "encounter" if item.area is not None:
                texts += [*item.item.trigger, *item.item.gm_notes]
    for area in location.areas:
        for npc in map(ADVENTURE.npc, area.npcs):
            texts += [npc.role or "", *npc.appearance, *npc.roleplaying, *npc.knows]
    return [text for text in texts if text]


def test_the_scene_prompt_holds_its_location_and_no_other() -> None:
    prompt = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))

    for text in content("old-mill"):
        assert text in prompt, text
    for text in content("crow-creek"):
        assert text not in prompt, text


def test_the_scene_prompt_names_every_path_to_reveal() -> None:
    prompt = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))

    for item in nested(ADVENTURE.location("old-mill")):
        if item.kind in ("secret", "read-aloud block"):
            assert item.path in prompt, item.path
    assert (
        "Way to a5: trapdoor, under the sacks, hidden until old-mill/a3/trapdoor is revealed."
        in prompt
    )


def test_the_scene_prompt_says_how_to_read_and_when_to_reveal() -> None:
    prompt = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))

    assert "Read the arrival's block when the scene starts, and an area's block" in prompt
    assert 'A block\'s "when" is for you' in prompt
    assert "Only then call reveal with the secret's path" in prompt


def test_a_persons_stat_block_stays_out_of_the_prompt() -> None:
    prompt = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))
    tobin = ADVENTURE.npc("miller-tobin")
    stat_block = ADVENTURE.monster(tobin.stat_block)

    assert "Tobin, The miller" in prompt
    assert stat_block.name not in prompt
    assert not any(action.text[0] in prompt for action in stat_block.actions)
    assert "a person's game statistics, like the opponent's, are never told" in prompt.lower()


# A scene at the table.


async def test_a_scripted_scene_sends_the_table_exactly_what_was_revealed() -> None:
    table = TableSession(
        ScriptedScene(
            (
                Call("reveal", {"path": "old-mill/arrival"}),
                Say("What do you do?"),
            ),
            (
                Call("reveal", {"path": "old-mill/a3/enter"}),
                Say("The sacks are piled high."),
            ),
            (
                Say("You heave the last sack aside. "),
                Call("reveal", {"path": "old-mill/a3/trapdoor"}),
                Say("Who goes first?"),
            ),
        ),
        adventure=ADVENTURE,
    )

    seat(table)
    for text in ("We walk up to the mill", "We go into the grain store", "I move the sacks"):
        table.declare_action(DeclaredAction(text=text))
        await table.turns.wait()
    table.events.close()
    sent = [event.model_dump(exclude={"turn_id"}) async for _, event in table.events.subscribe()]

    def turn(action: str, *between: dict) -> list[dict]:
        started = {"type": "turn_started", "action": {"text": action, "character_id": None}}
        return [started, *between, {"type": "turn_finished"}]

    def told(text: str) -> dict:
        return {"type": "narration_delta", "text": text}

    def read(path: str, text: str) -> dict:
        return {"type": "read_aloud", "path": path, "text": [text]}

    assert sent == [
        *turn(
            "We walk up to the mill",
            read(
                "old-mill/arrival",
                "The mill wheel stands still in the weir, green with moss. The door hangs open.",
            ),
            told("What do you do?"),
        ),
        *turn(
            "We go into the grain store",
            read(
                "old-mill/a3/enter",
                "Sacks of grain, gnawed open. Something scurries behind them.",
            ),
            told("The sacks are piled high."),
        ),
        *turn(
            "I move the sacks",
            told("You heave the last sack aside. "),
            read(
                "old-mill/a3/trapdoor/found",
                "Under the last sack: an iron ring set in the floor.",
            ),
            told("Who goes first?"),
        ),
    ]
    assert table.state.revealed == [
        "old-mill/arrival",
        "old-mill/a3/enter",
        "old-mill/a3/trapdoor",
        "old-mill/a3/trapdoor/found",
    ]


# What the scene prompt says about the ways, the areas and the rules (#116, review).


def test_every_way_says_what_it_is_and_where_it_lies() -> None:
    location = ADVENTURE.location("old-mill")
    prompt = scene_prompt("en", ADVENTURE, location)

    for area in location.areas:
        for connection in area.connections:
            assert f"Way to {connection.to}: {connection.via}, {connection.direction}" in prompt


def test_an_area_without_a_block_is_described_from_its_notes() -> None:
    prompt = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))

    yard = prompt.split("## A1 Yard")[1].split("##")[0]
    grain_store = prompt.split("## A3 Grain store")[1].split("##")[0]
    assert "No read-aloud block: describe it from its notes." in yard
    assert "No read-aloud block" not in grain_store


def test_an_encounter_names_its_opponents_monster_ids() -> None:
    prompt = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))

    assert "Encounter old-mill/a3/rats: 1d4+1 × Mill Rat (monster id mill-rat)." in prompt


def test_an_encounter_is_started_by_its_path_once_its_trigger_is_met() -> None:
    prompt = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))

    assert "(monster id mill-rat). Starts when: When anyone moves the sacks." in prompt
    assert 'An encounter starts when what its "starts when" says comes true' in prompt
    assert "call start_encounter with the encounter's path, not with the monsters" in prompt


def test_the_scene_and_the_fight_share_the_rules_of_the_game() -> None:
    scene = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))
    fight = fight_prompt("en", iteration_001_repository())
    shared = scene[: scene.index("The adventure's own text:")]

    assert fight.startswith(shared)
    for rule in (
        "the difficulty class of every check and saving throw",
        "Tell the players only what their characters perceive or already know",
        "call start_encounter: with the encounter's path when the adventure names the fight",
        "otherwise with each monster's id and how many of it there are",
        "Call end_turn as soon as a turn is done, before you ask the next combatant",
        "Every hit on the dying character is a failure",
        "at three failures the character is dead (add_condition dead)",
    ):
        assert rule in shared, rule


def test_the_scene_says_how_to_read_and_what_a_way_tells() -> None:
    prompt = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))

    for rule in (
        "call reveal with its path before you narrate anything about that moment",
        "Never repeat, retell or paraphrase what a block says",
        "an area itself is never revealed",
        "The party knows an area only once it has been inside",
        "Never name, hint at or guess what lies behind one",
    ):
        assert rule in prompt, rule
