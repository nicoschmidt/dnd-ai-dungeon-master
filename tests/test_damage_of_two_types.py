"""An attack that hurts in two ways (#110).

The Hot Lantern of the Rat Keeper in `tests/fixtures/the-old-mill/` (original content):
1d4 + 1 bludgeoning and 1d6 fire, on fixed dice.
"""

from pathlib import Path

import pytest
from fakes import FixedDice

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.events.contract import PartyUpdated
from dungeon_master.journal import Journal, Rolled, ToolCalled
from dungeon_master.orchestration.prompt import scene_prompt
from dungeon_master.session.party import Character
from dungeon_master.session.state import SessionState
from dungeon_master.tools.toolbox import ToolBox

ADVENTURE = FileSystemAdventureRepository(
    Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
)


class Fight:
    """The Rat Keeper's turn against Mira: armour class 12, 9 hit points."""

    def __init__(self) -> None:
        self.mira = Character(
            id="mira",
            name="Mira",
            character_class="Wizard",
            level=2,
            armour_class=12,
            max_hit_points=9,
            current_hit_points=9,
        )
        self.state = SessionState(party=[self.mira])
        self.dice = FixedDice(20)
        self.published: list = []
        self.journal = Journal("test")
        self.tools = ToolBox(
            self.state,
            self.published.append,
            adventure=ADVENTURE,
            dice=self.dice,
            journal=self.journal,
        )
        self.call("start_encounter", opponents=[{"monster": "rat-keeper"}])
        self.call("record_initiative", character_id="mira", total=5, dexterity_modifier=1)
        self.published.clear()

    def call(self, tool: str, **arguments):
        result = self.tools.call(tool, arguments)
        assert result.ok, result.reason
        return result

    def lantern(self, *dice: int) -> dict:
        self.dice.then(*dice)
        data = self.call("opponent_attack", attack="Hot Lantern", target_id="mira").data
        assert self.dice.unused == []
        return data


@pytest.fixture
def fight() -> Fight:
    return Fight()


def test_a_hit_deals_both_parts_and_names_them(fight: Fight) -> None:
    hit = fight.lantern(10, 2, 4)

    assert hit["outcome"] == "hit"
    assert hit["damage_parts"] == [
        {"amount": 3, "damage_type": "bludgeoning"},
        {"amount": 4, "damage_type": "fire"},
    ]
    assert (hit["damage_rolled"], hit["damage_taken"]) == (7, 7)
    assert fight.mira.current_hit_points == 2
    assert [type(event) for event in fight.published] == [PartyUpdated]


def test_a_miss_rolls_neither(fight: Fight) -> None:
    miss = fight.lantern(8)

    assert miss["outcome"] == "miss"
    assert "damage_parts" not in miss
    assert fight.mira.current_hit_points == 9


def test_a_critical_hit_doubles_the_dice_of_both(fight: Fight) -> None:
    fight.mira.max_hit_points = fight.mira.current_hit_points = 30

    hit = fight.lantern(20, 1, 2, 3, 4)

    assert [part["amount"] for part in hit["damage_parts"]] == [1 + 2 + 1, 3 + 4]
    assert fight.mira.current_hit_points == 30 - 11


@pytest.mark.parametrize(
    ("dice", "failures"), [((10, 1, 1), 1), ((20, 1, 1, 1, 1), 2)], ids=["hit", "critical"]
)
def test_one_hit_on_a_dying_character_counts_once(
    fight: Fight, dice: tuple[int, ...], failures: int
) -> None:
    fight.mira.current_hit_points = 0
    fight.mira.conditions = ["unconscious"]

    hit = fight.lantern(*dice)

    assert len(hit["damage_parts"]) == 2
    assert (hit["death_save_failures"], hit["killed"]) == (failures, False)


def test_the_sum_decides_whether_it_kills_outright(fight: Fight) -> None:
    """Neither the 5 nor the 6 reaches 9 on its own."""
    fight.mira.current_hit_points = 0
    fight.mira.conditions = ["unconscious"]

    hit = fight.lantern(10, 4, 6)

    assert hit["killed"] is True
    assert fight.mira.conditions == ["dead"]


def test_the_journal_has_every_part_with_its_dice(fight: Fight) -> None:
    fight.lantern(10, 2, 4)

    call = [r for r in fight.journal.records if isinstance(r, ToolCalled)][-1]
    rolls = [r for r in fight.journal.records if isinstance(r, Rolled) and r.tool_call == call.seq]
    assert [(r.purpose, r.expression, tuple(r.dice), r.total) for r in rolls] == [
        ("Hot Lantern: attack", "1d20+3", (10,), 13),
        ("Hot Lantern: bludgeoning damage", "1d4+1", (2,), 3),
        ("Hot Lantern: fire damage", "1d6", (4,), 4),
    ]
    assert call.result["damage_parts"][1] == {"amount": 4, "damage_type": "fire"}


def test_an_attack_of_one_type_names_its_part_too(fight: Fight) -> None:
    fight.dice.then(15, 3)
    hit = fight.call("opponent_attack", attack="Cudgel", target_id="mira").data

    assert hit["damage_parts"] == [{"amount": 3, "damage_type": "bludgeoning"}]
    assert hit["rolls"][1]["purpose"] == "Cudgel: damage"


def test_a_player_can_halve_the_part_the_character_resists(fight: Fight) -> None:
    """The sheet has the resistance (ADR-0004), so the difference comes back as healing."""
    fight.lantern(10, 2, 4)
    fight.call("heal", character_id="mira", amount=4 - 4 // 2)
    prompt = scene_prompt("en", ADVENTURE, ADVENTURE.location("old-mill"))

    assert fight.mira.current_hit_points == 9 - 3 - 2
    assert "Tell the player each of them" in prompt
    assert "that part counts half, rounded down, and the others in full" in prompt
