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
from dungeon_master.orchestration.prompt import turn_prompt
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


# What the dungeon master is told in every turn of a fight (#164).


def told(table: Table) -> str:
    state = table.tools.state()
    return turn_prompt(None, state.party, state.encounter, opponents=state.opponents)


ENDS_WITH = (
    "It goes on until you call end_turn. When it is done, call end_turn and play every opponent "
    "that follows in this same answer, until a character acts. Never stop at saying that an "
    "opponent acts next."
)


def test_a_turn_in_a_fight_lists_who_is_standing_and_says_what_ends_it() -> None:
    table = Table()
    table.two_rats()
    table.call("apply_damage", target="mill-rat-1", amount=7, damage_type="slashing")
    table.call("apply_damage", target="mill-rat-2", amount=2, damage_type="slashing")
    table.call("add_condition", target="mill-rat-2", condition="prone")

    assert (
        "\nThe opponents, 1 of 2 still standing. Their numbers are for you alone, never for the "
        "players:\n"
        "- Mill Rat 1 (id mill-rat-1): down, 0/7 HP\n"
        "- Mill Rat 2 (id mill-rat-2): standing, 5/7 HP, prone\n"
        f"\nRound 1, Brann's turn. {ENDS_WITH}"
    ) in told(table)


def test_a_turn_that_stopped_on_an_opponent_says_what_it_has_done_already() -> None:
    table = Table()
    table.two_rats()
    table.call("end_turn")
    table.bite("mill-rat-1", 2)

    prompt = told(table)

    assert "- Mill Rat 1 (id mill-rat-1): standing, 7/7 HP, attacks made this turn: 1\n" in prompt
    assert f"Round 1, Mill Rat 1's turn. {ENDS_WITH}" in prompt


def test_before_the_turn_order_is_fixed_the_opponents_are_listed_and_no_turn_is_running() -> None:
    table = Table()
    table.start({"monster": "mill-rat", "count": 2}, initiative=(8, 3))

    prompt = told(table)

    assert "The opponents, 2 of 2 still standing." in prompt
    assert "The fight has started; the turn order is not fixed yet." in prompt
    assert "end_turn" not in prompt


def test_without_a_fight_no_opponent_is_listed() -> None:
    table = Table()
    before = told(table)
    table.two_rats()
    table.call("end_encounter", outcome="opponent_fled")
    after = told(table)

    assert "No fight has started." in before
    assert "The fight has ended: opponent_fled." in after
    for prompt in (before, after):
        assert "The opponents" not in prompt and "end_turn" not in prompt


BRANNS_TURN = (
    "It is still Brann's turn. When it is done, call end_turn and play every opponent that "
    "follows in the same answer. If the fight is over, call end_encounter instead."
)
BRANN_ATTACKS = {"character_id": "brann", "opponent_id": "mill-rat-1"}


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("resolve_player_attack", {**BRANN_ATTACKS, "total": 17}),
        ("resolve_player_attack", {**BRANN_ATTACKS, "total": 3}),
        ("apply_damage", {"target": "mill-rat-1", "amount": 7, "damage_type": "slashing"}),
        ("apply_damage", {"target": "mira", "amount": 1, "damage_type": "fire"}),
    ],
)
def test_on_a_characters_turn_the_result_says_that_it_is_still_running(
    tool: str, arguments: dict
) -> None:
    table = Table()
    table.two_rats()

    result = table.call(tool, **arguments)

    assert result.ok, result.reason
    assert result.data["note"] == BRANNS_TURN


def test_on_an_opponents_turn_the_result_says_that_no_player_can_act_yet() -> None:
    table = Table()
    table.two_rats()
    table.call("end_turn")
    note = (
        "It is still Mill Rat 1's turn. When it is done, call end_turn before you finish this "
        "answer or ask a player to act. If the fight is over, call end_encounter instead."
    )

    bite = table.bite("mill-rat-1", 2)
    damage = table.call("apply_damage", target="mira", amount=1, damage_type="fire")

    assert bite.ok and damage.ok
    assert (bite.data["note"], damage.data["note"]) == (note, note)


def test_damage_without_a_running_turn_says_nothing_of_one() -> None:
    table = Table()
    damage = {"target": "mira", "amount": 1, "damage_type": "fire"}

    without = table.call("apply_damage", **damage)
    table.start({"monster": "mill-rat", "count": 2}, initiative=(8, 3))
    not_fixed = table.call("apply_damage", **damage)

    assert without.ok and not_fixed.ok
    assert "note" not in without.data and "note" not in not_fixed.data


# Leaving a fight that goes on (#162).

GONE = "Mill Rat 1 has left the fight and takes no more part."


def test_an_opponent_leaves_on_its_own_turn_and_end_turn_still_ends_it(table: Table) -> None:
    table.two_rats()
    table.call("end_turn")
    table.published.clear()

    left = table.call("opponent_leaves", opponent_id="mill-rat-1")

    assert left.ok, left.reason
    assert (left.data["left"], left.data["still_standing"]) == ("Mill Rat 1", ["Mill Rat 2"])
    assert left.data["note"].startswith("It is still Mill Rat 1's turn. When it is done, call end_")
    assert table.acting() == "mill-rat-1"
    (gone,) = table.published
    assert gone.encounter.opponents == [
        EncounterOpponent(id="mill-rat-1", name="Mill Rat 1", down=False, left=True),
        EncounterOpponent(id="mill-rat-2", name="Mill Rat 2", down=False),
    ]
    updates = [
        r.event.opponent
        for r in table.journal.records
        if isinstance(r, StateEvent) and isinstance(r.event, OpponentUpdated)
    ]
    assert (updates[-1].id, updates[-1].left) == ("mill-rat-1", True)
    order = []
    for _ in range(4):
        table.call("end_turn")
        order.append(table.acting())
    assert order == ["mill-rat-2", "mira", "brann", "mill-rat-2"]


def test_an_opponent_leaves_on_anothers_turn_and_nothing_reaches_it_any_more(
    table: Table,
) -> None:
    table.two_rats()

    left = table.call("opponent_leaves", opponent_id="mill-rat-1")
    refused = [
        table.call(
            "resolve_player_attack", character_id="brann", total=17, opponent_id="mill-rat-1"
        ),
        table.call("opponent_saving_throw", opponent_id="mill-rat-1", ability="dexterity", dc=12),
        table.call("apply_damage", target="mill-rat-1", amount=3, damage_type="fire"),
        table.call("opponent_attack", opponent_id="mill-rat-1", attack="Bite", target_id="mira"),
        table.call("opponent_leaves", opponent_id="mill-rat-1"),
    ]
    table.call("end_turn")

    assert left.data["note"].startswith("It is still Brann's turn.")
    assert [(r.ok, r.reason) for r in refused] == [(False, GONE)] * 5
    assert table.state.opponents[0].current_hit_points == 7
    assert table.acting() == "mill-rat-2"


def test_when_the_last_one_standing_leaves_the_result_says_to_end_the_fight(table: Table) -> None:
    table.two_rats()
    table.call("apply_damage", target="mill-rat-1", amount=7, damage_type="slashing")

    last = table.call("opponent_leaves", opponent_id="mill-rat-2")

    assert last.data["still_standing"] == []
    assert "call end_encounter" in last.data["note"]
    assert table.call("end_encounter", outcome="opponent_defeated").ok


def test_when_all_have_left_they_fled_and_were_not_defeated(table: Table) -> None:
    table.two_rats()
    for rat in ("mill-rat-1", "mill-rat-2"):
        assert table.call("opponent_leaves", opponent_id=rat).ok

    defeated = table.call("end_encounter", outcome="opponent_defeated")

    assert defeated.reason == "No opponent is down: all of them have left the fight."
    assert table.call("end_encounter", outcome="opponent_fled").ok


def test_one_that_leaves_before_the_turn_order_is_fixed_gets_no_turn(table: Table) -> None:
    table.start({"monster": "mill-rat", "count": 2}, initiative=(18, 3))

    left = table.call("opponent_leaves", opponent_id="mill-rat-1")
    table.call("record_initiative", character_id="brann", total=16, dexterity_modifier=1)
    table.call("record_initiative", character_id="mira", total=5, dexterity_modifier=0)

    assert left.ok and "note" not in left.data
    assert table.encounter.turn_order[0].id == "mill-rat-1"
    assert table.acting() == "brann"


def test_leaving_is_refused_for_one_that_is_down_and_without_a_fight(table: Table) -> None:
    before = table.call("opponent_leaves")
    table.two_rats()
    table.call("apply_damage", target="mill-rat-1", amount=7, damage_type="slashing")
    down = table.call("opponent_leaves", opponent_id="mill-rat-1")
    unnamed = table.call("opponent_leaves")
    table.call("end_encounter", outcome="parley")
    after = table.call("opponent_leaves", opponent_id="mill-rat-2")

    assert before.reason.startswith("No encounter has started.")
    assert down.reason == "Mill Rat 1 is down: it takes no more part in the fight."
    assert unnamed.reason.startswith("There are 2 opponents: name one by its id.")
    assert after.reason.startswith("The encounter has ended.")
    assert not any(o.left for o in table.state.opponents)


def test_the_turns_prompt_lists_one_that_has_left_and_does_not_count_it(table: Table) -> None:
    table.two_rats()
    table.call("opponent_leaves", opponent_id="mill-rat-1")

    prompt = told(table)

    assert "The opponents, 1 of 2 still standing." in prompt
    assert "- Mill Rat 1 (id mill-rat-1): has left the fight, 7/7 HP\n" in prompt
