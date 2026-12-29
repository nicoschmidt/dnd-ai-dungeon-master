"""The players' map: a sketch of the areas the party has been in (docs/adventure-package.md).

It is drawn from the boxes the package gives each area, those that touch as one
room (`shapes.py`), and from the ways between them, never from the dungeon
master's image: of that, only its proportions are read. An area the party has not
been in is neither named nor drawn. A way to it ends where it leaves the known area.
"""

from collections.abc import Collection, Sequence

import imagesize
from pydantic import BaseModel, ConfigDict, Field

from ..adventure.models import Location
from ..adventure.paths import known_connections
from ..adventure.repository import AdventureRepository
from .shapes import Shape, Spot, between, join

NEAR = 0.1
"""How far apart two places may be for a way to be drawn between them, in heights of the map.

One that leads further, such as a stairway to the next floor, only says where it leads.
"""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class SketchArea(_Model):
    """An area the party has been in."""

    number: int = Field(description="Its number on the sketch: the order the party entered in.")
    name: str
    here: bool = Field(description="Whether the party is there now.")


class SketchBox(_Model):
    x: float
    y: float
    w: float
    h: float


class SketchSpot(_Model):
    x: float
    y: float


class SketchWall(_Model):
    """A straight piece of a place's outline."""

    start: SketchSpot
    end: SketchSpot


class SketchPlace(_Model):
    """One place where a map shows an area. An area can have several."""

    area: int = Field(description="The area's number.")
    boxes: list[SketchBox] = Field(
        description="What it covers. A place that is not a rectangle has several, which touch."
    )
    walls: list[SketchWall] = Field(
        description="Its outline, without the edges where its boxes meet."
    )
    leads_away: list[int | None] = Field(
        description="The ways from here that do not end nearby, such as a stairway: each the "
        "number of the area it leads to, or null while the party has not been there."
    )


class SketchWay(_Model):
    """A way the party knows, from the outline of one place to the outline of the next."""

    start: SketchSpot
    end: SketchSpot | None = Field(description="Null while the party has not been there.")


class SketchMap(_Model):
    """What the party has seen of one map. The unit is the map's height, in both directions."""

    places: list[SketchPlace]
    ways: list[SketchWay]


class Sketch(_Model):
    areas: list[SketchArea] = Field(description="In the order the party entered them.")
    maps: list[SketchMap]


NO_SKETCH = Sketch(areas=[], maps=[])
"""What takes the last place's sketch off the players' screen when a new one has none yet."""


def draw(
    adventure: AdventureRepository,
    location: Location,
    entered: Sequence[str],
    area: str | None,
    revealed: Collection[str],
) -> Sketch | None:
    """The sketch of the `entered` areas, by their paths, with the party in `area`.

    None when the package says of none of them where it is.
    """
    places = _places(adventure, location)
    names = {a.id: a.name for a in location.areas}
    numbers = {path.split("/")[-1]: number for number, path in enumerate(entered, 1)}
    ways: list[tuple[str, SketchWay]] = []
    leads_away: dict[str, list[int | None]] = {id: [] for id in numbers}
    drawn: set[tuple[str, ...]] = set()
    for known, connection in known_connections(location, revealed):
        here, there = known.id, connection.to.split("/")[-1]
        if here not in numbers:
            continue
        nearby = _nearby(places[here], places[there])
        # Between two areas nearby, the way there and the way back are one.
        way = (here, there) if nearby is None else tuple(sorted((here, there)))
        if way in drawn:
            continue
        drawn.add(way)
        if nearby is None:
            leads_away[here].append(numbers.get(there))
        else:
            map_id, start, end = nearby
            reached = _rounded(end) if there in numbers else None
            ways.append((map_id, SketchWay(start=_rounded(start), end=reached)))
    maps: dict[str, SketchMap] = {}
    for id, number in numbers.items():
        for nth, (map_id, shape) in enumerate(places[id]):
            maps.setdefault(map_id, SketchMap(places=[], ways=[])).places.append(
                _place(number, shape, leads_away[id] if nth == 0 else [])
            )
    for map_id, way in ways:
        maps[map_id].ways.append(way)
    if not maps:
        return None
    return Sketch(
        areas=[
            SketchArea(number=number, name=names[id], here=f"{location.id}/{id}" == area)
            for id, number in numbers.items()
        ],
        maps=list(maps.values()),
    )


def _place(area: int, shape: Shape, leads_away: list[int | None]) -> SketchPlace:
    boxes = []
    for (left, right), (top, bottom) in shape.boxes:
        x, y = round(left, 4), round(top, 4)
        # From the rounded edges, so that boxes that touch still do.
        w, h = round(round(right, 4) - x, 4), round(round(bottom, 4) - y, 4)
        boxes.append(SketchBox(x=x, y=y, w=w, h=h))
    walls = [
        SketchWall(start=_rounded(start), end=_rounded(end))
        for start, end in (wall.ends for wall in shape.walls)
    ]
    return SketchPlace(area=area, boxes=boxes, walls=walls, leads_away=leads_away)


def _places(
    adventure: AdventureRepository, location: Location
) -> dict[str, list[tuple[str, Shape]]]:
    """Every area's places, each with its map, stretched to the map's proportions."""
    maps = {region.map for area in location.areas for region in area.region}
    width = {id: _proportion(adventure, id) for id in maps}
    return {
        area.id: [
            (map_id, shape)
            for map_id in dict.fromkeys(r.map for r in area.region)
            for shape in join(
                ((r.x * width[map_id], (r.x + r.w) * width[map_id]), (r.y, r.y + r.h))
                for r in area.region
                if r.map == map_id
            )
        ]
        for area in location.areas
    }


def _proportion(adventure: AdventureRepository, asset_id: str) -> float:
    """The image's width in heights of it; 1 when its file does not say."""
    with adventure.open_asset(asset_id) as image:
        width, height = imagesize.get(image)
    return width / height if width > 0 and height > 0 else 1


def _nearby(
    here: list[tuple[str, Shape]], there: list[tuple[str, Shape]]
) -> tuple[str, Spot, Spot] | None:
    """The map and the two ends of the shortest way between them, if it is short enough."""
    ways = [(*between(a, b), map_id) for map_id, a in here for other, b in there if map_id == other]
    if not ways:
        return None
    gap, start, end, map_id = min(ways)
    return (map_id, start, end) if gap <= NEAR else None


def _rounded(spot: Spot) -> SketchSpot:
    return SketchSpot(x=round(spot[0], 4), y=round(spot[1], 4))
