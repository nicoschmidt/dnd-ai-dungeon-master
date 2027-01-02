"""What a game has: the places it plays at, and its quests."""

from collections.abc import Mapping
from dataclasses import dataclass

from ..adventure.library import quest_places, to_play
from ..adventure.models import Location, Quest
from ..adventure.repository import AdventureRepository, UnknownContent
from .quests import available
from .state import QuestState


@dataclass(frozen=True)
class Holding:
    """The locations a game plays at, first the one it began at, and its quests."""

    places: tuple[Location, ...] = ()
    """None in the built-in fight."""
    quests: tuple[Quest, ...] = ()
    """One, or none, in a game that does not play the adventure."""


def of_adventure(
    adventure: AdventureRepository,
    began_at: str,
    party_at: str | None,
    stands: Mapping[str, QuestState],
) -> Holding:
    """What a game that plays the adventure has now (ADR-0012, points 2 to 4).

    Its quests are those the party has accepted or completed, and every other that can be
    played and is available. Its places are where it began, those of its quests, and where the
    party is. Worked out from the package each time: one that is not there any more, or holds
    nothing to play, is left out.
    """
    quests = []
    ids = [began_at]
    for quest in adventure.quests():
        try:
            at = [place.id for place in quest_places(adventure, quest)]
        except UnknownContent:
            at = []
        if quest.id in stands or (at and available(quest, stands)):
            quests.append(quest)
            ids += at
    if party_at is not None:
        ids.append(party_at)
    places = []
    for id in dict.fromkeys(ids):
        try:
            places.append(to_play(adventure, id))
        except UnknownContent:
            continue
    return Holding(tuple(places), tuple(quests))
