"""Damage that comes from no attack: a trap, a hazard, an opponent's breath (#188).

On the example package of `tests/fixtures/the-old-mill/` (original content), with fixed dice.
"""

from pathlib import Path

import pytest
from fakes import FixedDice

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.events.contract import EncounterUpdated, PartyUpdated
from dungeon_master.journal import Journal, Rolled, ToolCalled
from dungeon_master.orchestration.prompt import GAME
from dungeon_master.session.party import Character
from dungeon_master.session.state import SessionState
from dungeon_master.tools.toolbox import ToolBox

ADVENTURE = FileSystemAdventureRepository(
    Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
)
NOBODY_HURT = "Nothing was rolled, and nobody took damage."


def character(id: str, name: str, **values) -> Character:
    return Character(
        **{
            "id": id,
            "name": name,
            "character_class": "Fighter",
            "level": 2,
            "armour_class": 14,
            "max_hit_points": 20,
            "current_hit_points": 20,
        }
        | values
    )


class Table:
    """Brann, Mira and Odo, outside a fight until one is started."""

    def __init__(self, *dice: int, **brann) -> None:
        self.state = SessionState(
            party=[
                character("brann", "Brann", **brann),
                character("mira", "Mira"),
                character("odo", "Odo"),
            ]
        )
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

    def call(self, tool: str, **arguments):
        return self.tools.call(tool, arguments)

    def gears(self, dice: str = "2d6", type: str = "bludgeoning", **takes: str):
        return self.call(
            "effect_damage",
            source="Mill gears",
            dice=dice,
            damage_type=type,
            targets=[{"target": id.replace("_", "-"), "takes": t} for id, t in takes.items()],
        )

    def fight(self, *monsters: str) -> None:
        """Against the monsters, who act after Brann and before the others."""
        self.dice.then(*[12] * len(monsters))
        opponents = [{"monster": m} for m in monsters]
        assert self.call("start_encounter", opponents=opponents).ok
        for id, total in (("brann", 20), ("mira", 2), ("odo", 1)):
            self.call("record_initiative", character_id=id, total=total, dexterity_modifier=0)
        self.published.clear()

    def hit_points(self) -> list[int]:
        return [c.current_hit_points for c in self.state.party]


# Outside a fight.


def test_a_trap_hurts_a_character_outside_a_fight() -> None:
    table = Table(3, 4)

    result = table.gears(brann="all")

    assert result.ok, result.reason
    assert result.data["damage_rolled"] == 7
    assert result.data["source"] == "Mill gears"
    assert result.data["targets"] == [
        {
            "takes": "all",
            "damage_taken": 7,
            "absorbed_by_temporary_hit_points": 0,
            "death_save_failures": 0,
            "killed": False,
            "target": "brann",
            "current_hit_points": 13,
            "max_hit_points": 20,
            "temporary_hit_points": 0,
            "conditions": [],
        }
    ]
    assert "note" not in result.data
    assert [type(event) for event in table.published] == [PartyUpdated]


def test_one_roll_hurts_three_characters_by_their_saving_throws() -> None:
    table = Table(3, 4)

    result = table.gears(brann="all", mira="half", odo="nothing")

    assert table.hit_points() == [13, 17, 20]
    assert [t["damage_taken"] for t in result.data["targets"]] == [7, 3, 0]
    assert len(result.data["rolls"]) == 1
    assert [type(event) for event in table.published] == [PartyUpdated]


def test_temporary_hit_points_go_first() -> None:
    table = Table(3, 4, temporary_hit_points=5)

    table.gears(brann="all")

    brann = table.state.party[0]
    assert (brann.current_hit_points, brann.temporary_hit_points) == (18, 0)


def test_a_character_falls_to_0() -> None:
    table = Table(3, 4, current_hit_points=6)

    result = table.gears(brann="all")

    assert result.data["targets"][0]["conditions"] == ["unconscious"]
    assert table.hit_points() == [0, 20, 20]


def test_a_character_at_0_fails_a_death_save_only_when_it_takes_damage() -> None:
    table = Table(3, 4, 3, 4, current_hit_points=0, conditions=["unconscious"])

    spared = table.gears(brann="nothing")
    hurt = table.gears(brann="half")

    assert spared.data["targets"][0]["death_save_failures"] == 0
    assert hurt.data["targets"][0]["death_save_failures"] == 1


def test_so_much_damage_kills_outright() -> None:
    table = Table(*[10] * 4)

    result = table.gears(dice="4d10", brann="all")

    assert result.data["targets"][0]["killed"]
    assert table.state.party[0].conditions == ["dead"]


def test_what_is_taken_off_the_dice_never_heals() -> None:
    table = Table(1)

    assert table.gears(dice="1d4-3", brann="all").data["damage_rolled"] == 0
    assert table.hit_points() == [20, 20, 20]


def test_the_roll_is_journaled_with_its_dice_and_its_purpose() -> None:
    table = Table(3, 4)

    table.gears(dice="2d6+1", brann="all", mira="half")

    (call,) = [r for r in table.journal.records if isinstance(r, ToolCalled)]
    (roll,) = [r for r in table.journal.records if isinstance(r, Rolled)]
    assert call.name == "effect_damage"
    assert (roll.tool_call, roll.purpose) == (call.seq, "Mill gears: bludgeoning damage")
    assert (roll.expression, list(roll.dice), roll.total) == ("2d6+1", [3, 4], 8)


# In a fight.


def test_an_opponents_defences_apply() -> None:
    """The Old Dough is immune to slashing, and Brann is not."""
    table = Table()
    table.fight("old-dough")
    table.dice.then(3, 4, 3, 4)

    cut = table.gears(type="slashing", old_dough="all", brann="all")
    crushed = table.gears(opponent="half")

    assert [t["damage_taken"] for t in cut.data["targets"]] == [0, 7]
    assert crushed.data["targets"][0]["current_hit_points"] == 29


def test_a_resistance_halves_what_the_saving_throw_left() -> None:
    table = Table()
    table.fight("old-dough")
    opponent = table.state.opponents[0]
    opponent.monster = opponent.monster.model_copy(update={"resistances": ("fire",)})
    table.dice.then(5, 6, 5, 6)

    whole = table.gears(type="fire", old_dough="all")
    half = table.gears(type="fire", old_dough="half")

    # 11 is halved to 5. After a saving throw it is 5, and 2 of that.
    assert [r.data["targets"][0]["damage_taken"] for r in (whole, half)] == [5, 2]


def test_it_is_bound_to_no_turn_and_is_none_of_the_attacks() -> None:
    table = Table()
    table.fight("old-dough")
    table.dice.then(1, 1, 1, 1, 15, 2)

    on_branns_turn = table.gears(brann="all")
    table.call("end_turn")
    on_its_own = table.gears(brann="all")
    attack = table.call(
        "opponent_attack", opponent_id="old-dough", attack="Slap", target_id="brann"
    )

    assert "It is still Brann's turn." in on_branns_turn.data["note"]
    assert "It is still Old Dough's turn." in on_its_own.data["note"]
    assert attack.ok, attack.reason


def test_the_table_sees_an_opponent_go_down() -> None:
    table = Table()
    table.fight("old-dough")
    table.dice.then(*[8] * 4)

    result = table.gears(dice="4d8", old_dough="all")

    assert result.data["targets"][0]["defeated"]
    (event,) = table.published
    assert isinstance(event, EncounterUpdated)
    assert event.encounter.opponents[0].down


# Refused, before anything is rolled.


@pytest.mark.parametrize(
    ("dice", "reason"),
    [
        ("7", "'7' is not dice. Write them as 4d8 or 2d6+3."),
        ("2W6", "'2W6' is not dice. Write them as 4d8 or 2d6+3."),
        ("2d7", "There is no d7. Dice: d4, d6, d8, d10, d12, d20, d100."),
        ("0d6", "An effect rolls 1 to 40 dice, not 0."),
        ("41d6", "An effect rolls 1 to 40 dice, not 41."),
        ("2d6+101", "An effect adds at most 100 to its dice, not 101."),
    ],
)
def test_dice_beyond_any_sense_are_refused(dice: str, reason: str) -> None:
    table = Table()

    assert table.gears(dice=dice, brann="all").reason == f"{reason} {NOBODY_HURT}"
    assert (table.hit_points(), table.published) == ([20, 20, 20], [])


def test_40_dice_are_rolled() -> None:
    assert Table(*[1] * 40).gears(dice="40d6", brann="half").data["damage_rolled"] == 40


@pytest.mark.parametrize(
    ("wrong", "reason"),
    [
        ("nobody", "No character or opponent 'nobody'."),
        ("mira", "Mira is named twice."),
        ("brann", "Brann is dead."),
    ],
)
def test_one_wrong_target_spares_everybody(wrong: str, reason: str) -> None:
    table = Table(conditions=["dead"], current_hit_points=0)

    result = table.call(
        "effect_damage",
        source="Mill gears",
        dice="2d6",
        damage_type="bludgeoning",
        targets=[{"target": "mira", "takes": "all"}, {"target": wrong, "takes": "half"}],
    )

    assert result.reason.startswith(reason)
    assert result.reason.endswith(NOBODY_HURT)
    assert (table.hit_points(), table.published) == ([0, 20, 20], [])


def test_an_opponent_is_refused_outside_a_fight_when_down_and_when_it_has_left() -> None:
    table = Table()
    outside = table.gears(mira="all", opponent="all")
    table.fight("old-dough", "mill-rat")
    table.call("apply_damage", target="old-dough", amount=40, damage_type="fire")
    down = table.gears(mira="all", old_dough="all")
    table.call("opponent_leaves", opponent_id="mill-rat")
    left = table.gears(mira="all", mill_rat="all")

    assert not outside.ok
    assert down.reason.startswith("Old Dough is down")
    assert left.reason.startswith("Mill Rat has left the fight")
    assert table.hit_points() == [20, 20, 20]


def test_the_only_opponent_named_by_id_and_as_opponent_is_named_twice() -> None:
    table = Table()
    table.fight("old-dough")

    result = table.gears(old_dough="all", opponent="half")

    assert result.reason == f"Old Dough is named twice. {NOBODY_HURT}"


@pytest.mark.parametrize(
    "change",
    [{"targets": []}, {"source": ""}, {"targets": [{"target": "brann", "takes": "double"}]}],
    ids=["nobody", "no source", "takes double"],
)
def test_arguments_without_sense_are_refused(change: dict) -> None:
    arguments = {
        "source": "Mill gears",
        "dice": "2d6",
        "damage_type": "bludgeoning",
        "targets": [{"target": "brann", "takes": "all"}],
    }

    assert not Table().call("effect_damage", **arguments | change).ok


# What the dungeon master is told.


def test_the_prompt_says_when_to_use_it_and_not_to_make_up_a_number() -> None:
    assert "call effect_damage once" in GAME
    assert "Never make up a damage number, and never take the average" in GAME
