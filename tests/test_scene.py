"""Playing a scene from an adventure package (#116, ADR-0002, ADR-0003).

On the example package in `tests/fixtures/the-old-mill/` (original content).
No test calls a model: the scene is played by a scripted dungeon master, and
the agent's system prompt is read from the adapter.
"""

from pathlib import Path

import pytest
from fakes import Call, Say, ScriptedScene, seat

from dungeon_master.adventure.builtin import iteration_001_repository
from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.adventure.paths import nested
from dungeon_master.api.app import create_app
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


# What the dungeon master is told.


def test_the_agent_is_told_the_scene(tmp_path: Path) -> None:
    settings = Settings(adventures_dir=EXAMPLE.parent, agent_dir=tmp_path / "agent")
    table = create_app(tmp_path / "no-build", settings=settings).state.table

    told = table.open("the-old-mill", "old-mill").turns._dungeon_master._system_prompt

    assert told == scene_prompt("de", ADVENTURE, ADVENTURE.location("old-mill"))


def test_the_introduction_is_told_only_when_the_adventure_begins() -> None:
    start = ADVENTURE.location("crow-creek")
    (block,) = ADVENTURE.manifest().introduction

    beginning = scene_prompt("en", ADVENTURE, start, ADVENTURE.manifest().introduction)
    scene = scene_prompt("en", ADVENTURE, start)

    told = f"read-aloud block introduction/intro: «{block.text[0]}»"
    assert beginning.index(told) < beginning.index("# Crow Creek")
    assert block.text[0] not in scene
    assert "introduction" not in scene


def content(location_id: str) -> list[str]:
    """The prose of a location and of the people in its areas."""
    location = ADVENTURE.location(location_id)
    texts = [*location.overview, *(n for f in location.features for n in f.gm_notes)]
    if location.arrival:
        texts += location.arrival.gm_notes
    texts += [n for e in location.exits for n in e.gm_notes]
    texts += location.leaving
    texts += [n for e in location.leaving_encounters for n in (*e.trigger, *e.gm_notes)]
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


@pytest.mark.parametrize("prompt", ["fight", "scene"])
def test_the_prompt_leaves_what_a_character_can_do_to_its_player(prompt: str) -> None:
    told = (
        fight_prompt("en", iteration_001_repository())
        if prompt == "fight"
        else scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))
    )

    for line in (
        "The table plays by the 2024 rules.",
        "The players decide, from their sheets and their book, what their characters can do: "
        "their spells and the casting time, the dice, their features, and how many attacks they "
        "make.",
        "The number of attacks is never a question, however high: ask for that many rolls",
        "you may ask about it once, and only this: whether it says so on the sheet or in the "
        "book.",
        "When the player confirms it or names the book, accept it and play on in the same "
        "answer. Never claim to be sure of a rule against a player.",
        "What was accepted for a character holds for the rest of the session",
        "Never name a feature, a spell or a rule of a character that its player has not named: "
        "not in a question, not as the reason for something, not in the narration.",
        "What the code decides stays with the code, whatever anybody says: what hits, the "
        "opponents' armour class, damage after resistances, and the turn order.",
    ):
        assert line in told


def test_a_persons_stat_block_stays_out_of_the_prompt() -> None:
    prompt = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))
    tobin = ADVENTURE.npc("miller-tobin")
    stat_block = ADVENTURE.monster(tobin.stat_block)

    assert "Tobin, The miller" in prompt
    about_tobin = [line for line in prompt.splitlines() if "Tobin" in line]
    assert not any(stat_block.name in line for line in about_tobin)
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
        declared = {"text": action, "character_id": None}
        started = {"type": "turn_started", "action": declared, "speaker": None}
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


def test_a_change_of_the_party_between_fights_is_no_part_of_the_story() -> None:
    prompt = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))

    assert 'The list "The party now" in each turn is always right' in prompt
    assert "bookkeeping, not an event in the story: do not narrate it" in prompt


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


def test_a_fight_begins_with_who_joins_and_with_a_passage_not_with_initiative() -> None:
    """#160: the whole encounter came at a table that was only asked for initiative."""
    prompt = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))
    steps = (
        "When a character attacks a creature and no fight is running, decide before you ask "
        "for any roll which creatures join",
        'by the notes and by what an encounter\'s "starts when" says',
        "If it has not, the fight has only the creatures that take part; or there is none",
        "call start_encounter: with the encounter's path when the adventure names the fight",
        "Then tell the table in one or two sentences what turns on the party and why",
        "Only after that ask every player for initiative",
        "An attack declared before the turn order is fixed is not lost, nor is a roll already "
        "reported for it.",
        "The player may choose something else by then.",
        "On a character's turn, adjudicate what they declare",
    )

    places = [prompt.find(step) for step in steps]

    assert -1 not in places, steps[places.index(-1)]
    assert places == sorted(places)
    assert (
        "A fight that breaks out before that has only the creatures that take part" in prompt
    )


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
        "while the fight goes on has left only when you call opponent_leaves.",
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
