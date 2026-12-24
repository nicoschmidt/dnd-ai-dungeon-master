"""The players' map: a sketch of the areas the party has been in (docs/adventure-package.md).

It is drawn from the boxes the package gives each area and from the ways between
them, never from the dungeon master's image: of that, only its proportions are
read. An area the party has not been in is neither named nor drawn. A way to it
ends where it leaves the known area.
"""

from collections.abc import Collection, Sequence
from math import dist

import imagesize
from pydantic import BaseModel, ConfigDict, Field

from ..adventure.models import Location
from ..adventure.paths import known_connections
from ..adventure.repository import AdventureRepository

NEAR = 0.1
"""How far apart two boxes may be for a way to be drawn between them, in heights of the map.

One that leads further, such as a stairway to the next floor, only says where it leads.
"""

type _Span = tuple[float, float]
type _Box = tuple[_Span, _Span]
"""From left to right, and from top to bottom."""
type _Spot = tuple[float, float]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class SketchArea(_Model):
    """An area the party has been in."""

    number: int = Field(description="Its number on the sketch: the order the party entered in.")
    name: str
    here: bool = Field(description="Whether the party is there now.")


class SketchBox(_Model):
    """One place where a map shows an area. An area can have several."""

    area: int = Field(description="The area's number.")
    x: float
    y: float
    w: float
    h: float
    leads_away: list[int | None] = Field(
        description="The ways from here that do not end nearby, such as a stairway: each the "
        "number of the area it leads to, or null while the party has not been there."
    )


class SketchSpot(_Model):
    x: float
    y: float


class SketchWay(_Model):
    """A way the party knows, from the edge of one box to the edge of the next."""

    start: SketchSpot
    end: SketchSpot | None = Field(description="Null while the party has not been there.")


class SketchMap(_Model):
    """What the party has seen of one map. The unit is the map's height, in both directions."""

    boxes: list[SketchBox]
    ways: list[SketchWay]


class Sketch(_Model):
    areas: list[SketchArea] = Field(description="In the order the party entered them.")
    maps: list[SketchMap]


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
    boxes = _boxes(adventure, location)
    names = {a.id: a.name for a in location.areas}
    numbers = {path.split("/")[-1]: number for number, path in enumerate(entered, 1)}
    ways: list[tuple[str, SketchWay]] = []
    leads_away: dict[str, list[int | None]] = {id: [] for id in numbers}
    drawn: set[tuple[str, ...]] = set()
    for known, connection in known_connections(location, revealed):
        here, there = known.id, connection.to.split("/")[-1]
        if here not in numbers:
            continue
        nearby = _nearby(boxes[here], boxes[there])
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
        for place, (map_id, ((left, right), (top, bottom))) in enumerate(boxes[id]):
            maps.setdefault(map_id, SketchMap(boxes=[], ways=[])).boxes.append(
                SketchBox(
                    area=number,
                    x=round(left, 4),
                    y=round(top, 4),
                    w=round(right - left, 4),
                    h=round(bottom - top, 4),
                    leads_away=leads_away[id] if place == 0 else [],
                )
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


def _boxes(adventure: AdventureRepository, location: Location) -> dict[str, list[tuple[str, _Box]]]:
    """Every area's boxes, each with its map, stretched to the map's proportions."""
    maps = {region.map for area in location.areas for region in area.region}
    width = {id: _proportion(adventure, id) for id in maps}
    return {
        area.id: [
            (r.map, ((r.x * width[r.map], (r.x + r.w) * width[r.map]), (r.y, r.y + r.h)))
            for r in area.region
        ]
        for area in location.areas
    }


def _proportion(adventure: AdventureRepository, asset_id: str) -> float:
    """The image's width in heights of it; 1 when its file does not say."""
    with adventure.open_asset(asset_id) as image:
        width, height = imagesize.get(image)
    return width / height if width > 0 and height > 0 else 1


def _nearby(
    here: list[tuple[str, _Box]], there: list[tuple[str, _Box]]
) -> tuple[str, _Spot, _Spot] | None:
    """The map and the two ends of the shortest way between them, if it is short enough."""
    ways = [
        (*_between(a, b), map_id) for map_id, a in here for other, b in there if map_id == other
    ]
    if not ways:
        return None
    gap, start, end, map_id = min(ways)
    return (map_id, start, end) if gap <= NEAR else None


def _between(a: _Box, b: _Box) -> tuple[float, _Spot, _Spot]:
    """How far apart two boxes are, and where a way between them leaves `a` and enters `b`.

    It runs between the two edges that face each other; when one box lies in the
    other, as a house in its yard, between the two on the side where they are closest.
    """
    inside = _holds(a, b) or _holds(b, a)
    sides = []
    for axis in (0, 1):
        (a_low, a_high), (b_low, b_high) = a[axis], b[axis]
        if inside:
            sides += [(abs(a_low - b_low), axis, a_low, b_low)]
            sides += [(abs(a_high - b_high), axis, a_high, b_high)]
        else:
            sides += [(a_high - b_low, axis, a_high, b_low), (b_high - a_low, axis, a_low, b_high)]
    _, axis, leaves, enters = min(sides)
    across = 1 - axis
    middle = (max(a[across][0], b[across][0]) + min(a[across][1], b[across][1])) / 2
    start = _spot(axis, leaves, _within(middle, a[across]))
    end = _spot(axis, enters, _within(middle, b[across]))
    return 0 if inside else dist(start, end), start, end


def _holds(outer: _Box, inner: _Box) -> bool:
    return all(o[0] <= i[0] and i[1] <= o[1] for o, i in zip(outer, inner, strict=True))


def _within(value: float, span: _Span) -> float:
    return min(max(value, span[0]), span[1])


def _spot(axis: int, along: float, across: float) -> _Spot:
    return (along, across) if axis == 0 else (across, along)


def _rounded(spot: _Spot) -> SketchSpot:
    return SketchSpot(x=round(spot[0], 4), y=round(spot[1], 4))
