"""Attacks per turn, the next turn, and an outcome the state must not contradict."""

from dungeon_master.rules.encounter import (
    CharacterStatus,
    OpponentStatus,
    check_attack_allowed,
    check_outcome,
    next_turn,
)
from dungeon_master.rules.results import Refused

UP = CharacterStatus("Brann", 12, frozenset())
DOWN = CharacterStatus("Mira", 0, frozenset({"unconscious"}))
DEAD = CharacterStatus("Tov", 0, frozenset({"dead"}))
OGRE = [OpponentStatus("Ogre", 30)]


def test_the_opponent_may_attack_as_often_as_its_stat_block_declares() -> None:
    assert check_attack_allowed(0, 2) is None
    assert check_attack_allowed(1, 2) is None
    assert isinstance(check_attack_allowed(2, 2), Refused)


def test_the_first_turn_starts_round_one() -> None:
    assert next_turn([True] * 3, None, 0) == (0, 1)


def test_the_turn_passes_down_the_order() -> None:
    assert next_turn([True] * 3, 0, 1) == (1, 1)


def test_after_the_last_combatant_a_new_round_begins() -> None:
    assert next_turn([True] * 3, 2, 1) == (0, 2)


def test_a_downed_combatant_is_passed_over_and_may_start_a_new_round() -> None:
    assert next_turn([True, False, True], 0, 1) == (2, 1)
    assert next_turn([True, True, False], 1, 1) == (0, 2)
    assert next_turn([False, True], None, 0) == (1, 1)


def test_opponent_defeated_is_refused_while_any_opponent_stands() -> None:
    rats = [OpponentStatus("Mill Rat 1", 0), OpponentStatus("Mill Rat 2", 3)]

    refused = check_outcome("opponent_defeated", rats, [UP])

    assert isinstance(refused, Refused)
    assert refused.reason == "Still standing: Mill Rat 2 (3 hit points)."
    assert check_outcome("opponent_defeated", [OpponentStatus("Ogre", 0)], [UP]) is None


def test_an_opponent_that_left_does_not_stand_in_the_way_of_defeated() -> None:
    down, gone = OpponentStatus("Mill Rat 1", 0), OpponentStatus("Mill Rat 2", 3, left=True)

    assert check_outcome("opponent_defeated", [down, gone], [UP]) is None
    assert check_outcome("opponent_fled", [down, gone], [UP]) is None

    all_gone = check_outcome("opponent_defeated", [gone], [UP])
    assert isinstance(all_gone, Refused)
    assert all_gone.reason == "No opponent is down: all of them have left the fight."
    assert check_outcome("opponent_fled", [gone], [UP]) is None


def test_party_defeated_is_refused_while_anyone_is_conscious() -> None:
    refused = check_outcome("party_defeated", OGRE, [DOWN, UP, DEAD])

    assert isinstance(refused, Refused)
    assert "Brann" in refused.reason
    assert check_outcome("party_defeated", OGRE, [DOWN, DEAD]) is None


def test_fleeing_and_parley_are_the_models_judgement() -> None:
    for outcome in ("opponent_fled", "party_fled", "parley"):
        assert check_outcome(outcome, OGRE, [UP]) is None
