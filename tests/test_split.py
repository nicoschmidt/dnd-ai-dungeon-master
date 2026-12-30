"""An opponent that splits in two in a running fight (#186).

On the Old Dough of `tests/fixtures/the-old-mill/` (original content): large, 32 hit points,
immune to the slashing damage that splits it, with fixed dice.
"""

import json
from pathlib import Path

import pytest
from fakes import FixedDice

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.events.contract import EncounterUpdated
from dungeon_master.journal import Journal, OpponentUpdated, StateEvent
from dungeon_master.orchestration.prompt import recap, scene_prompt, turn_prompt
from dungeon_master.rules.encounter import Half, join_behind, split_in_two
from dungeon_master.rules.results import Refused
from dungeon_master.saves.game import SavedState, restore, snapshot
from dungeon_master.session.party import Character
from dungeon_master.session.state import SessionState
from dungeon_master.tools.toolbox import ToolBox

ADVENTURE = FileSystemAdventureRepository(
    Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
)
DOUGH = {"monster": "old-dough"}


def character(id: str, name: str) -> Character:
    return Character(
        id=id,
        name=name,
        character_class="Fighter",
        level=2,
        armour_class=14,
        max_hit_points=20,
        current_hit_points=20,
    )


class Fight:
    """Brann (18), then the Old Dough (12 - 2 = 10), then Mira (5)."""

    def __init__(self, *opponents: dict, dice: tuple[int, ...] = (12,), ordered=True) -> None:
        self.state = SessionState(party=[character("brann", "Brann"), character("mira", "Mira")])
        self.dice = FixedDice(*dice)
        self.published: list = []
        self.journal = Journal("test")
        self.tools = ToolBox(
            self.state,
            self.published.append,
            adventure=ADVENTURE,
            dice=self.dice,
            journal=self.journal,
        )
        self.started = self.call("start_encounter", opponents=list(opponents or [DOUGH]))
        assert self.started.ok, self.started.reason
        if ordered:
            self.fix_the_order()

    def call(self, tool: str, **arguments):
        return self.tools.call(tool, arguments)

    def fix_the_order(self) -> None:
        self.call("record_initiative", character_id="brann", total=18, dexterity_modifier=1)
        self.call("record_initiative", character_id="mira", total=5, dexterity_modifier=1)

    def split(self, id: str = "old-dough"):
        return self.call("opponent_splits", opponent_id=id)

    def opponents(self) -> list[tuple[str, str, str, int]]:
        return [(o.id, o.name, o.size, o.current_hit_points) for o in self.state.opponents]

    def order(self) -> list[str]:
        return [c.name for c in self.state.encounter.turn_order]

    def acting(self) -> str:
        return self.order()[self.state.encounter.current_turn]

    def next(self) -> str:
        return self.call("end_turn").data["acting"]


# The rules.


@pytest.mark.parametrize(
    ("hit_points", "size", "half"),
    [
        (32, "large", Half(16, "medium")),
        (15, "gargantuan", Half(7, "huge")),
        (2, "small", Half(1, "tiny")),
        (3, "small", Half(1, "tiny")),
    ],
)
def test_each_has_half_the_hit_points_and_is_one_size_smaller(hit_points, size, half) -> None:
    assert split_in_two(hit_points, size) == half


@pytest.mark.parametrize(("hit_points", "size"), [(1, "large"), (0, "large"), (40, "tiny")])
def test_too_few_hit_points_or_the_smallest_size_cannot_split(hit_points, size) -> None:
    assert isinstance(split_in_two(hit_points, size), Refused)


@pytest.mark.parametrize(
    ("place", "current", "after"), [(1, 0, (2, 0)), (1, 1, (2, 1)), (1, 2, (2, 3)), (0, 1, (1, 2))]
)
def test_a_newcomer_leaves_the_turn_with_whoever_has_it(place, current, after) -> None:
    assert join_behind(place, current) == after


# In a fight.


def test_a_blow_that_does_nothing_can_split_it_on_a_characters_turn() -> None:
    fight = Fight()
    blow = fight.call("apply_damage", target="old-dough", amount=7, damage_type="slashing")

    split = fight.split()

    assert (blow.data["damage_taken"], blow.data["current_hit_points"]) == (0, 32)
    assert split.ok, split.reason
    assert split.data["opponents"] == [
        {"id": "old-dough", "name": "Old Dough", "size": "medium", "current_hit_points": 16},
        {"id": "old-dough-2", "name": "Old Dough 2", "size": "medium", "current_hit_points": 16},
    ]
    assert fight.order() == ["Brann", "Old Dough", "Old Dough 2", "Mira"]
    assert "Tell the split in this same answer" in split.data["note"]
    assert "It is still Brann's turn." in split.data["note"]
    assert [fight.acting(), fight.next(), fight.next(), fight.next(), fight.next()] == [
        "Brann",
        "Old Dough",
        "Old Dough 2",
        "Mira",
        "Brann",
    ]


def test_a_split_after_its_turn_takes_no_turn_away() -> None:
    fight = Fight()
    fight.next()
    assert fight.next() == "Mira"

    fight.split()

    assert (fight.acting(), fight.state.encounter.round) == ("Mira", 1)
    assert (fight.next(), fight.state.encounter.round) == ("Brann", 2)


def test_a_split_on_its_own_turn_keeps_its_attacks_and_gives_the_second_its_own() -> None:
    fight = Fight()
    fight.next()
    slap = {"attack": "Slap", "target_id": "brann"}
    fight.dice.then(2, 2)
    assert fight.call("opponent_attack", opponent_id="old-dough", **slap).ok

    fight.split()

    assert fight.acting() == "Old Dough"
    assert not fight.call("opponent_attack", opponent_id="old-dough", **slap).ok
    assert fight.next() == "Old Dough 2"
    assert fight.call("opponent_attack", opponent_id="old-dough-2", **slap).ok


def test_it_splits_until_it_is_too_small() -> None:
    fight = Fight()
    fight.split()
    fight.split()
    fight.split("old-dough-2")
    fight.split("old-dough-3")

    assert fight.opponents() == [
        ("old-dough", "Old Dough", "small", 8),
        ("old-dough-3", "Old Dough 3", "tiny", 4),
        ("old-dough-5", "Old Dough 5", "tiny", 4),
        ("old-dough-2", "Old Dough 2", "small", 8),
        ("old-dough-4", "Old Dough 4", "small", 8),
    ]
    assert fight.order() == ["Brann", *(name for _, name, _, _ in fight.opponents()), "Mira"]
    assert fight.split("old-dough-5").reason == (
        "Old Dough 5 cannot split. It is tiny, and cannot get any smaller."
    )


def test_before_the_order_is_fixed_both_take_the_initiative_that_was_rolled() -> None:
    fight = Fight(ordered=False)

    split = fight.split()
    assert split.ok, split.reason
    assert fight.state.encounter.turn_order == []
    fight.fix_the_order()

    assert fight.order() == ["Brann", "Old Dough", "Old Dough 2", "Mira"]
    assert {o.initiative.total for o in fight.state.opponents} == {10}
    assert (fight.acting(), fight.dice.unused) == ("Brann", [])


def test_the_second_has_an_id_and_a_name_nobody_had() -> None:
    """The rat that was Mill Rat 1 is the Rat Keeper now, and its old name stays taken."""
    disguised = {"monster": "rat-keeper", "seen_as": "mill-rat"}
    fight = Fight(disguised, {"monster": "mill-rat"}, dice=(1, 9, 9))
    fight.call("opponent_shows_itself", opponent_id="mill-rat-1")
    assert [o.name for o in fight.state.opponents] == ["Rat Keeper", "Mill Rat 2"]

    fight.split("mill-rat-1")
    fight.split("mill-rat-2")

    assert [(o.id, o.name) for o in fight.state.opponents] == [
        ("mill-rat-1", "Rat Keeper"),
        ("rat-keeper-2", "Rat Keeper 2"),
        ("mill-rat-2", "Mill Rat 2"),
        ("mill-rat-3", "Mill Rat 3"),
    ]


def test_conditions_stay_with_the_first() -> None:
    fight = Fight()
    fight.call("add_condition", target="old-dough", condition="prone")

    fight.split()

    assert [o.conditions for o in fight.state.opponents] == [["prone"], []]


def test_both_count_for_the_end_of_the_fight() -> None:
    fight = Fight()
    fight.split()
    burn = {"amount": 16, "damage_type": "fire"}

    fight.call("apply_damage", target="old-dough", **burn)
    early = fight.call("end_encounter", outcome="opponent_defeated")
    fight.call("apply_damage", target="old-dough-2", **burn)

    assert early.reason == "Still standing: Old Dough 2 (16 hit points)."
    assert fight.call("end_encounter", outcome="opponent_defeated").ok


# Refused.


def test_it_is_refused_without_a_running_fight() -> None:
    fight = Fight()
    fight.call("end_encounter", outcome="parley")

    assert not fight.split().ok
    assert len(fight.state.opponents) == 1


@pytest.mark.parametrize(
    ("tool", "arguments", "reason"),
    [
        (
            "apply_damage",
            {"target": "old-dough", "amount": 32, "damage_type": "fire"},
            "Old Dough is down: it takes no more part in the fight.",
        ),
        (
            "opponent_leaves",
            {"opponent_id": "old-dough"},
            "Old Dough has left the fight and takes no more part.",
        ),
        (
            "apply_damage",
            {"target": "old-dough", "amount": 31, "damage_type": "fire"},
            "Old Dough cannot split. It has too few hit points to split: each of the two needs "
            "at least 1.",
        ),
    ],
    ids=["down", "left", "one hit point"],
)
def test_it_is_refused_for_one_that_cannot(tool: str, arguments: dict, reason: str) -> None:
    fight = Fight()
    assert fight.call(tool, **arguments).ok
    before = len(fight.published)

    assert fight.split().reason == reason
    assert (len(fight.state.opponents), len(fight.published)) == (1, before)


def test_it_is_refused_in_disguise_until_it_shows_itself() -> None:
    fight = Fight(DOUGH | {"seen_as": "mill-rat"})

    refused = fight.split("mill-rat")
    fight.call("opponent_shows_itself", opponent_id="mill-rat")

    assert "Call opponent_shows_itself first" in refused.reason
    assert fight.split("mill-rat").ok
    assert [(o.id, o.name) for o in fight.state.opponents] == [
        ("mill-rat", "Old Dough"),
        ("old-dough-2", "Old Dough 2"),
    ]


# What the table, the game master and the dungeon master get.


def test_the_table_and_the_game_master_have_both_at_once() -> None:
    fight = Fight()
    fight.published.clear()

    fight.split()

    (event,) = fight.published
    assert isinstance(event, EncounterUpdated)
    assert [o.name for o in event.encounter.opponents] == ["Old Dough", "Old Dough 2"]
    assert "medium" not in event.model_dump_json()
    hidden = [
        r.event.opponent
        for r in fight.journal.records
        if isinstance(r, StateEvent) and isinstance(r.event, OpponentUpdated)
    ][-2:]
    assert [(o.id, o.size, o.current_hit_points, o.initiative) for o in hidden] == [
        ("old-dough", "medium", 16, 10),
        ("old-dough-2", "medium", 16, 10),
    ]


def test_the_dungeon_master_reads_reactions_and_knows_the_sizes() -> None:
    fight = Fight()
    told = fight.started.data["monsters"]["old-dough"]
    fight.split()
    now = turn_prompt(
        None, fight.state.party, fight.state.encounter, opponents=fight.state.opponents
    )
    game = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))

    assert told["size"] == "large"
    assert "it splits into two" in told["reactions"]["Rise Apart"]
    assert "- Old Dough 2 (id old-dough-2): standing, 16/32 HP, now medium" in now
    assert "Before you tell the outcome of an attack, read the reactions" in game
    assert "call opponent_splits and tell the split in the fiction in the same answer" in game


# Saved and continued.


def test_a_saved_fight_keeps_both() -> None:
    fight = Fight()
    fight.split()

    saved = SavedState.model_validate_json(snapshot(fight.state).model_dump_json())
    state = restore(saved, ADVENTURE)

    assert state == fight.state
    assert "Old Dough, for you alone: Size: large." in recap([], state)


def test_a_fight_saved_before_has_the_size_of_the_stat_block() -> None:
    raw = json.loads(snapshot(Fight().state).model_dump_json())
    del raw["opponents"][0]["size"]

    (opponent,) = restore(SavedState.model_validate(raw), ADVENTURE).opponents

    assert opponent.size == "large"
