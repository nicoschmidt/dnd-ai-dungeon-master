"""Whether a quest can be taken on, by how the quests of a game stand (#189, ADR-0012)."""

import pytest

from dungeon_master.adventure.models import Quest
from dungeon_master.session.quests import available
from dungeon_master.session.state import QuestState

NOTICES = ["lights", "debt", "dough"]


def quest(**availability) -> Quest:
    return Quest.model_validate(
        {"id": "the-ford", "name": "The Ford", "availability": availability}
    )


def completed(count: int) -> dict[str, QuestState]:
    return dict.fromkeys(NOTICES[:count], "completed")


def test_one_from_the_start_is_always_available() -> None:
    assert available(quest(initial=True), {})
    assert available(quest(initial=True), completed(3))


@pytest.mark.parametrize(("count", "expected"), [(0, False), (1, False), (2, False), (3, True)])
def test_without_a_number_all_have_to_be_completed(count: int, expected: bool) -> None:
    assert available(quest(after=NOTICES), completed(count)) is expected


@pytest.mark.parametrize(("count", "expected"), [(0, False), (1, False), (2, True), (3, True)])
def test_at_least_two_of_three(count: int, expected: bool) -> None:
    assert available(quest(after=NOTICES, at_least=2), completed(count)) is expected


def test_any_two_of_them_are_enough() -> None:
    stands: dict[str, QuestState] = {"lights": "completed", "dough": "completed"}

    assert available(quest(after=NOTICES, at_least=2), stands)


def test_an_accepted_quest_and_one_not_named_do_not_count() -> None:
    stands: dict[str, QuestState] = {
        "lights": "completed",
        "debt": "accepted",
        "the-well": "completed",
    }

    assert not available(quest(after=NOTICES, at_least=2), stands)


def test_a_quest_named_twice_counts_once() -> None:
    once = quest(after=["lights", "lights", "debt"], at_least=2)

    assert not available(once, completed(1))
    assert available(once, completed(2))
