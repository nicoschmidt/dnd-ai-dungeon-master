"""Starting an encounter of the adventure by its path, counted for the party (#115).

On the example package, original content in tests/fixtures/the-old-mill/:

- old-mill/rats-on-the-path, on the way there: one Mill Rat per character
  plus one, at most five;
- old-mill/a3/rats, in the grain store: 1d4+1 Mill Rats, or two for a party
  of at most three;
- old-mill/angry-villagers, when leaving: three Villagers.

With fixed dice.
"""

from pathlib import Path

import pytest
from fakes import FixedDice

from dungeon_master.adventure.builtin import iteration_001_repository
from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.journal import Journal, Rolled
from dungeon_master.session.party import Character
from dungeon_master.session.state import SessionState
from dungeon_master.tools.result import ToolResult
from dungeon_master.tools.toolbox import ToolBox

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"


def party(size: int) -> list[Character]:
    return [
        Character(
            id=f"pc-{n}",
            name=f"Character {n}",
            character_class="Fighter",
            level=2,
            armour_class=14,
            max_hit_points=20,
            current_hit_points=20,
        )
        for n in range(1, size + 1)
    ]


class Table:
    def __init__(self, size: int, adventure=None) -> None:
        self.state = SessionState(party=party(size))
        self.dice = FixedDice()
        self.journal = Journal("test")
        self.tools = ToolBox(
            self.state,
            lambda event: None,
            adventure=adventure or FileSystemAdventureRepository(EXAMPLE),
            dice=self.dice,
            journal=self.journal,
        )

    def start(self, *dice: int, **arguments) -> ToolResult:
        self.dice.then(*dice)
        return self.tools.call("start_encounter", arguments)

    def opponents(self) -> list[str]:
        return [o.id for o in self.state.opponents]


def rats(n: int) -> list[str]:
    return [f"mill-rat-{i}" for i in range(1, n + 1)]


@pytest.mark.parametrize(("size", "count"), [(3, 4), (4, 5), (6, 5)])
def test_a_count_per_character_counts_the_party_up_to_its_limit(size: int, count: int) -> None:
    table = Table(size)

    result = table.start(*[10] * count, encounter="old-mill/rats-on-the-path")

    assert result.ok, result.reason
    assert table.opponents() == rats(count)
    assert table.dice.unused == []


def test_a_dice_count_is_rolled_and_journaled() -> None:
    table = Table(4)

    result = table.start(3, *[10] * 4, encounter="old-mill/a3/rats")

    assert result.ok, result.reason
    assert table.opponents() == rats(4)
    (count, *initiative) = result.data["rolls"]
    assert (count["purpose"], count["expression"], count["total"]) == (
        "Mill Rat: how many",
        "1d4+1",
        4,
    )
    assert len(initiative) == 4
    journaled = [r for r in table.journal.records if isinstance(r, Rolled)]
    assert journaled[0].purpose == "Mill Rat: how many"


def test_a_scaling_entry_that_matches_the_party_replaces_the_opponents() -> None:
    table = Table(3)

    result = table.start(10, 10, encounter="old-mill/a3/rats")

    assert result.ok, result.reason
    assert table.opponents() == rats(2)
    assert [r["purpose"] for r in result.data["rolls"]] == [
        "Mill Rat 1: initiative",
        "Mill Rat 2: initiative",
    ]


def test_an_encounter_when_leaving_starts_with_its_stat_blocks() -> None:
    table = Table(2)

    result = table.start(10, 10, 10, encounter="old-mill/angry-villagers")

    assert result.ok, result.reason
    opponents = table.state.opponents
    assert [(o.id, o.monster.armour_class, o.current_hit_points) for o in opponents] == [
        ("villager-1", 10, 4),
        ("villager-2", 10, 4),
        ("villager-3", 10, 4),
    ]


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("old-mill/a3", "'old-mill/a3' names an area, not an encounter."),
        ("old-mill/a3/trapdoor", "'old-mill/a3/trapdoor' names a secret, not an encounter."),
        ("mill-rat", "'mill-rat' names an entity, not an encounter."),
        ("old-mill/a3/wolves", "No path 'old-mill/a3/wolves' in this adventure."),
    ],
)
def test_a_path_that_names_no_encounter_is_refused_naming_it(path: str, reason: str) -> None:
    table = Table(3)

    result = table.start(encounter=path)

    assert result.reason.startswith(reason)
    assert table.state.encounter is None


@pytest.mark.parametrize(
    "arguments",
    [{}, {"encounter": "old-mill/a3/rats", "opponents": [{"monster": "mill-rat"}]}],
)
def test_start_encounter_takes_either_a_path_or_the_opponents(arguments: dict) -> None:
    result = Table(3).start(**arguments)

    assert result.reason == (
        "Invalid arguments for start_encounter: arguments: "
        "Value error, give either encounter or opponents."
    )


def test_the_built_in_fight_still_starts_from_its_monster() -> None:
    table = Table(2, adventure=iteration_001_repository())

    result = table.start(10, opponents=[{"monster": "ogre"}])

    assert result.ok, result.reason
    assert table.opponents() == ["ogre"]
