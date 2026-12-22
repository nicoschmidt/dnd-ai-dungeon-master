"""The turn order and its tie rules (docs/domain/combat.md)."""

from dungeon_master.rules.initiative import InitiativeEntry, turn_order


def character(id: str, total: int, dex: int = 0) -> InitiativeEntry:
    return InitiativeEntry(id, "character", total, dex)


def opponent(total: int, dex: int = 0, id: str = "ogre") -> InitiativeEntry:
    return InitiativeEntry(id, "opponent", total, dex)


def ids(entries) -> list[str]:
    return [e.id for e in turn_order(entries)]


def test_highest_total_goes_first() -> None:
    assert ids([character("a", 8), opponent(15), character("b", 21)]) == ["b", "ogre", "a"]


def test_tied_characters_keep_the_order_they_were_reported_in() -> None:
    assert ids([character("a", 12, dex=1), character("b", 12, dex=4)]) == ["a", "b"]


def test_a_tie_with_the_opponent_goes_to_the_higher_dexterity_modifier() -> None:
    assert ids([character("a", 12, dex=3), opponent(12, dex=-1)]) == ["a", "ogre"]
    assert ids([character("a", 12, dex=-1), opponent(12, dex=3)]) == ["ogre", "a"]


def test_a_tie_on_dexterity_too_goes_to_the_character() -> None:
    assert ids([opponent(12, dex=2), character("a", 12, dex=2)]) == ["a", "ogre"]


def test_in_a_three_way_tie_each_character_is_placed_against_the_opponent() -> None:
    # a would go before b by reporting order, but only b beats the opponent.
    entries = [character("a", 12, dex=1), character("b", 12, dex=5), opponent(12, dex=3)]

    assert ids(entries) == ["b", "ogre", "a"]


def test_opponents_of_one_stat_block_act_one_after_another() -> None:
    rats = [opponent(14, dex=2, id="mill-rat-1"), opponent(14, dex=2, id="mill-rat-2")]

    assert ids([character("a", 16), *rats, character("b", 9)]) == [
        "a",
        "mill-rat-1",
        "mill-rat-2",
        "b",
    ]


def test_in_a_tie_with_several_opponents_each_character_finds_its_place() -> None:
    entries = [
        character("a", 12, dex=1),
        character("b", 12, dex=4),
        opponent(12, dex=0, id="villager"),
        opponent(12, dex=3, id="wolf"),
    ]

    # Wolf (3) before villager (0); b beats both, a only the villager.
    assert ids(entries) == ["b", "wolf", "a", "villager"]
