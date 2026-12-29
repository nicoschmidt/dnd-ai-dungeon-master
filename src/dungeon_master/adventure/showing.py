"""What the table may see: handouts, images marked `players`, and portraits (ADR-0003).

Handouts and images are revealed by their id. Ids are unique only within a kind, so what an id
names is looked up here and not with `resolve`: the handout first, then the image.
An image marked `gm` never comes out of `image_of` or `portrait_of`, whatever refers to it.
"""

from collections.abc import Iterable, Sequence

from .models import AssetEntry, Handout, Location, Monster, Npc
from .paths import Nested
from .repository import AdventureRepository, UnknownContent

Showable = Handout | AssetEntry

NOT_FOR_SHOWING = ("portrait", "cover")
"""Kinds the dungeon master is not told of: portraits belong to people and monsters."""


def revealed_item(adventure: AdventureRepository, path: str) -> Nested | Showable:
    """What a revealed path names: something in a location, a handout or an image.

    Raises `UnknownContent` when it names nothing.
    """
    if "/" in path:
        found = adventure.resolve(path)
        assert isinstance(found, Nested)
        return found
    for lookup in (adventure.handout, adventure.asset):
        try:
            return lookup(path)
        except UnknownContent:
            continue
    raise UnknownContent(f"{path!r} is no handout and no image of this adventure.")


def image_of(adventure: AdventureRepository, item: Showable) -> AssetEntry | None:
    """The image the table sees with it, if there is one that players may see."""
    if isinstance(item, Handout):
        if item.asset is None:
            return None
        item = adventure.asset(item.asset)
    return item if item.visibility == "players" else None


def portrait_of(adventure: AdventureRepository, who: Monster | Npc) -> str | None:
    """The id of the portrait the table sees, if there is one that players may see."""
    if who.portrait is None:
        return None
    image = image_of(adventure, adventure.asset(who.portrait))
    return image.id if image else None


def shown_images(adventure: AdventureRepository, revealed: Iterable[str]) -> set[str]:
    """The ids of the images the `revealed` paths have shown to the table."""
    items = [revealed_item(adventure, path) for path in revealed]
    images = [image_of(adventure, item) for item in items if not isinstance(item, Nested)]
    return {image.id for image in images if image is not None}


def showable(adventure: AdventureRepository, places: Sequence[Location]) -> Sequence[Showable]:
    """What the dungeon master can show in a game that plays at `places`.

    Every handout, and every image for the players that is not a handout's own and
    not of any other location.
    """
    handouts = adventure.handouts()
    with_handout = {handout.asset for handout in handouts}
    elsewhere = {other.id for other in adventure.locations()} - {place.id for place in places}
    return [
        *handouts,
        *(
            asset
            for asset in adventure.assets()
            if asset.visibility == "players"
            and asset.kind not in NOT_FOR_SHOWING
            and asset.id not in with_handout
            and (asset.shows or "").split("/")[0] not in elsewhere
        ),
    ]
