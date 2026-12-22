"""Several opponents in one encounter (#114, docs/domain/combat.md).

On the example package's Mill Rat (AC 12, 7 hit points, Dexterity +2, Bite +4
for 1d4 + 2) and Villager (AC 10, 4 hit points, Dexterity +0), original
content in tests/fixtures/the-old-mill/, with fixed dice.
"""

from pathlib import Path

import pytest
from fakes import FixedDice

from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.events.contract import EncounterUpdated
from dungeon_master.journal import Journal, OpponentUpdated, StateEvent
from dungeon_master.session.party import Character
from dungeon_master.session.state import Encounter, EncounterOpponent, SessionState
from dungeon_master.tools.toolbox import ToolBox

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
ADVENTURE = FileSystemAdventureRepository(EXAMPLE)
RATS = "mill-rat-1 (Mill Rat 1), mill-rat-2 (Mill Rat 2)"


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


class Table:
    def __init__(self) -> None:
        self.state = SessionState(party=[character("brann", "Brann"), character("mira", "Mira")])
        self.dice = FixedDice()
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

    def start(self, *opponents: dict, initiative: tuple[int, ...] = (8,)):
        self.dice.then(*initiative)
        return self.call("start_encounter", opponents=list(opponents))

    def two_rats(self):
        """Brann (16), Mill Rat 1 (8 + 2 = 10), Mill Rat 2 (3 + 2 = 5), Mira (5).

        Mill Rat 2 goes before Mira on its higher Dexterity modifier.
        """
        self.start({"monster": "mill-rat", "count": 2}, initiative=(8, 3))
        self.call("record_initiative", character_id="brann", total=16, dexterity_modifier=1)
        self.call("record_initiative", character_id="mira", total=5, dexterity_modifier=0)

    def bite(self, rat: str, *dice: int):
        self.dice.then(*dice)
        return self.call("opponent_attack", opponent_id=rat, attack="Bite", target_id="mira")

    @property
    def encounter(self) -> Encounter:
        assert self.state.encounter is not None
        return self.state.encounter

    def acting(self) -> str:
        assert self.encounter.current_turn is not None
        return self.encounter.turn_order[self.encounter.current_turn].id


@pytest.fixture
def table() -> Table:
    return Table()


# Starting.


def test_several_of_one_stat_block_are_numbered_and_each_holds_its_own_state(
    table: Table,
) -> None:
    result = table.start({"monster": "mill-rat", "count": 2}, initiative=(8, 3))

    assert result.ok, result.reason
    assert [(o["id"], o["name"]) for o in result.data["opponents"]] == [
        ("mill-rat-1", "Mill Rat 1"),
        ("mill-rat-2", "Mill Rat 2"),
    ]
    assert [(o.id, o.current_hit_points, o.conditions) for o in table.state.opponents] == [
        ("mill-rat-1", 7, []),
        ("mill-rat-2", 7, []),
    ]
    assert table.published == [
        EncounterUpdated(
            encounter=Encounter(
                opponents=[
                    EncounterOpponent(id="mill-rat-1", name="Mill Rat 1", down=False),
                    EncounterOpponent(id="mill-rat-2", name="Mill Rat 2", down=False),
                ]
            )
        )
    ]


def test_one_of_a_stat_block_keeps_its_own_id_and_name(table: Table) -> None:
    table.start(
        {"monster": "mill-rat", "count": 2}, {"monster": "villager"}, initiative=(8, 3, 5)
    )

    assert [(o.id, o.name) for o in table.state.opponents] == [
        ("mill-rat-1", "Mill Rat 1"),
        ("mill-rat-2", "Mill Rat 2"),
        ("villager", "Villager"),
    ]


def test_every_opponent_rolls_its_own_initiative_and_takes_its_own_place(
    table: Table,
) -> None:
    """Rats 10, 17 and 5 (Dexterity +2), the villager 10 (+0); Brann 16, Mira 5.

    Mill Rat 1 goes before the villager it ties with on its higher Dexterity
    modifier, and Mill Rat 3 before Mira on the same rule.
    """
    result = table.start(
        {"monster": "mill-rat", "count": 3}, {"monster": "villager"}, initiative=(8, 15, 3, 10)
    )
    table.call("record_initiative", character_id="brann", total=16, dexterity_modifier=1)
    table.call("record_initiative", character_id="mira", total=5, dexterity_modifier=0)

    assert [r["purpose"] for r in result.data["rolls"]] == [
        "Mill Rat 1: initiative",
        "Mill Rat 2: initiative",
        "Mill Rat 3: initiative",
        "Villager: initiative",
    ]
    assert [o.initiative.total for o in table.state.opponents] == [10, 17, 5, 10]
    assert [c.id for c in table.encounter.turn_order] == [
        "mill-rat-2",
        "brann",
        "mill-rat-1",
        "villager",
        "mill-rat-3",
        "mira",
    ]


@pytest.mark.parametrize(
    ("opponents", "reason"),
    [
        (
            [{"monster": "mill-rat"}, {"monster": "mill-rat"}],
            "List each monster once, with how many of it there are: mill-rat.",
        ),
        ([{"monster": "owlbear"}], "No monster 'owlbear' in this adventure."),
    ],
)
def test_a_list_of_opponents_that_does_not_fit_is_refused(
    table: Table, opponents: list, reason: str
) -> None:
    result = table.call("start_encounter", opponents=opponents)

    assert result.reason.startswith(reason)
    assert table.state.encounter is None


# The turn order.


def test_each_opponent_has_its_own_place_in_the_turn_order(table: Table) -> None:
    table.two_rats()

    assert [c.id for c in table.encounter.turn_order] == [
        "brann",
        "mill-rat-1",
        "mill-rat-2",
        "mira",
    ]


def test_each_opponent_attacks_on_its_own_turn_only(table: Table) -> None:
    table.two_rats()
    table.call("end_turn")

    early = table.bite("mill-rat-2")
    first = table.bite("mill-rat-1", 15, 3)
    again = table.bite("mill-rat-1")
    table.call("end_turn")
    second = table.bite("mill-rat-2", 15, 1)

    assert early.reason == "It is Mill Rat 1's turn, not Mill Rat 2's."
    assert (first.data["attacker"], first.data["outcome"], first.data["damage_taken"]) == (
        "Mill Rat 1",
        "hit",
        5,
    )
    assert again.reason == "The opponent has made all 1 of its attacks this turn."
    assert (second.data["attacker"], second.data["damage_taken"]) == ("Mill Rat 2", 3)
    assert table.state.character("mira").current_hit_points == 12


# Damage, and an opponent that is down.


def test_damage_to_one_of_two_rats_leaves_the_other_untouched(table: Table) -> None:
    table.two_rats()

    result = table.call("apply_damage", target="mill-rat-2", amount=3, damage_type="slashing")

    assert (result.data["target"], result.data["current_hit_points"]) == ("mill-rat-2", 4)
    assert [o.current_hit_points for o in table.state.opponents] == [7, 4]
    hidden = [r.event for r in table.journal.records if isinstance(r, StateEvent)]
    assert [e.opponent.id for e in hidden if isinstance(e, OpponentUpdated)][-1:] == ["mill-rat-2"]


def test_one_rat_down_while_the_other_fights_on(table: Table) -> None:
    table.two_rats()
    table.published.clear()

    killed = table.call("apply_damage", target="mill-rat-1", amount=9, damage_type="slashing")
    again = table.call("apply_damage", target="mill-rat-1", amount=2, damage_type="slashing")
    order = []
    for _ in range(4):
        table.call("end_turn")
        order.append(table.acting())
    attacked = table.bite("mill-rat-1")
    ended = table.call("end_encounter", outcome="opponent_defeated")

    assert killed.data["defeated"] is True
    (downed, *_) = table.published
    assert downed.encounter.opponents == [
        EncounterOpponent(id="mill-rat-1", name="Mill Rat 1", down=True),
        EncounterOpponent(id="mill-rat-2", name="Mill Rat 2", down=False),
    ]
    assert again.reason == "Mill Rat 1 is down: it takes no more part in the fight."
    assert order == ["mill-rat-2", "mira", "brann", "mill-rat-2"]
    assert attacked.reason == "Mill Rat 1 is down: it takes no more part in the fight."
    assert ended.reason == "Still standing: Mill Rat 2 (7 hit points)."


def test_the_encounter_ends_defeated_once_every_opponent_is_down(table: Table) -> None:
    table.two_rats()
    for rat in ("mill-rat-1", "mill-rat-2"):
        table.call("apply_damage", target=rat, amount=7, damage_type="slashing")

    assert table.call("end_encounter", outcome="opponent_defeated").ok


# Naming an opponent.


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("resolve_player_attack", {"character_id": "brann", "total": 15}),
        ("opponent_saving_throw", {"ability": "dexterity", "dc": 13}),
        ("opponent_attack", {"attack": "Bite", "target_id": "mira"}),
        ("apply_damage", {"target": "opponent", "amount": 3, "damage_type": "slashing"}),
        ("add_condition", {"target": "opponent", "condition": "prone"}),
        ("remove_condition", {"target": "opponent", "condition": "prone"}),
    ],
)
def test_a_tool_that_names_no_opponent_among_several_is_refused_naming_them(
    table: Table, tool: str, arguments: dict
) -> None:
    table.two_rats()

    result = table.call(tool, **arguments)

    assert result.reason == f"There are 2 opponents: name one by its id. Opponents: {RATS}."


def test_an_unknown_target_is_refused_naming_the_characters_and_the_opponents(
    table: Table,
) -> None:
    table.two_rats()

    result = table.call("apply_damage", target="mill-rat-3", amount=3, damage_type="slashing")

    assert result.reason == (
        f"No character or opponent 'mill-rat-3'. Characters: brann, mira. Opponents: {RATS}."
    )


def test_an_attack_and_a_saving_throw_use_the_named_opponents_numbers(table: Table) -> None:
    table.start({"monster": "mill-rat"}, {"monster": "villager"}, initiative=(8, 3))
    table.call("record_initiative", character_id="brann", total=16, dexterity_modifier=1)
    table.call("record_initiative", character_id="mira", total=5, dexterity_modifier=0)

    def attack(opponent_id: str):
        return table.call(
            "resolve_player_attack", character_id="brann", total=11, opponent_id=opponent_id
        )

    # 11 misses the rat's AC 12 and hits the villager's AC 10.
    rat, villager = attack("mill-rat"), attack("villager")
    table.dice.then(10)
    saved = table.call(
        "opponent_saving_throw", opponent_id="mill-rat", ability="dexterity", dc=12
    )

    assert (rat.data["target"], rat.data["outcome"]) == ("Mill Rat", "miss")
    assert (villager.data["target"], villager.data["outcome"]) == ("Villager", "hit")
    assert (saved.data["opponent"], saved.data["success"]) == ("Mill Rat", True)
