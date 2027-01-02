"""Which quests of a game can be taken on (ADR-0012, point 3)."""

from collections.abc import Mapping

from ..adventure.models import InitiallyAvailable, Quest
from .state import QuestState


def available(quest: Quest, stands: Mapping[str, QuestState]) -> bool:
    """Whether the quest is available, by how the game's quests stand, each by its id.

    A quest the party has accepted does not count for another before it is completed.
    """
    availability = quest.availability
    if isinstance(availability, InitiallyAvailable):
        return True
    others = set(availability.after)
    needed = len(others) if availability.at_least is None else availability.at_least
    return sum(stands.get(id) == "completed" for id in others) >= needed
