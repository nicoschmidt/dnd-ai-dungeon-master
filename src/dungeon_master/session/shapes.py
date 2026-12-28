"""Rooms made of boxes: which boxes are one shape, its walls, and the way to another.

A package describes a room that is not a rectangle by several boxes that touch
(docs/adventure-package.md). Here they become one `Shape`. The unit is up to the
caller; `SEAM` is meant for heights of a map.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cached_property
from itertools import groupby, pairwise
from math import dist, inf
from operator import itemgetter

SEAM = 0.002
"""How far apart two edges may be and still be meant as the same one.

A package gives fractions with about three decimals, so what should meet can miss by that.
"""

type Span = tuple[float, float]
type Box = tuple[Span, Span]
"""From left to right, and from top to bottom."""
type Spot = tuple[float, float]


@dataclass(frozen=True)
class Wall:
    """A straight piece of an outline."""

    axis: int
    """0 for an upright wall, which is at an x; 1 for a level one, at a y."""
    at: float
    span: Span
    facing: int
    """Where outside is: 1 for right or down, -1 for left or up."""

    @property
    def ends(self) -> tuple[Spot, Spot]:
        return _spot(self.axis, self.at, self.span[0]), _spot(self.axis, self.at, self.span[1])


@dataclass(frozen=True)
class Shape:
    """Boxes that are one room. Those of one shape touch each other."""

    boxes: tuple[Box, ...]

    @cached_property
    def walls(self) -> tuple[Wall, ...]:
        """The outline, without the edges where its boxes meet."""
        return tuple(wall for axis in (0, 1) for wall in _walls(self.boxes, axis))

    def holds(self, other: "Shape") -> bool:
        """Whether all of the other lies in this one."""
        lines = [_lines(self.boxes + other.boxes, axis) for axis in (0, 1)]
        return all(
            _covered(self.boxes, spot)
            for x in _middles(lines[0])
            for y in _middles(lines[1])
            if _covered(other.boxes, spot := (x, y))
        )


def join(boxes: Iterable[Box]) -> list[Shape]:
    """One shape for all boxes that overlap or share a stretch of an edge, in their order.

    A box thinner than a seam is no room, and is left out.
    """
    groups: list[list[tuple[int, Box]]] = []
    for place, box in enumerate(boxes):
        if min(high - low for low, high in box) <= SEAM:
            continue
        touching = [group for group in groups if any(_touch(box, other) for _, other in group)]
        groups = [group for group in groups if group not in touching]
        groups.append(sorted([(place, box), *(entry for group in touching for entry in group)]))
    return [Shape(_aligned([box for _, box in group])) for group in sorted(groups)]


def between(a: Shape, b: Shape) -> tuple[float, Spot, Spot]:
    """How far apart two shapes are, and where a way between them leaves `a` and enters `b`.

    It runs between the two walls that face each other and are closest; when one shape
    lies in the other, as a house in its yard, between two on the same side.
    """
    inside = a.holds(b) or b.holds(a)
    ways = []
    for leaves in a.walls:
        for enters in b.walls:
            if leaves.axis != enters.axis or (leaves.facing == enters.facing) != inside:
                continue
            middle = (
                max(leaves.span[0], enters.span[0]) + min(leaves.span[1], enters.span[1])
            ) / 2
            start = _spot(leaves.axis, leaves.at, _within(middle, leaves.span))
            end = _spot(enters.axis, enters.at, _within(middle, enters.span))
            apart = (enters.at - leaves.at) * leaves.facing
            # From corner to corner both axes are as short: the one with the wider gap counts.
            ways.append((round(dist(start, end), 6), round(-apart, 6), leaves.axis, start, end))
    gap, _, _, start, end = min(ways)
    return 0 if inside else gap, start, end


def _touch(a: Box, b: Box) -> bool:
    shared = [min(p[1], q[1]) - max(p[0], q[0]) for p, q in zip(a, b, strict=True)]
    return min(shared) >= -SEAM and max(shared) > SEAM


def _aligned(boxes: Sequence[Box]) -> tuple[Box, ...]:
    """The boxes with edges that are meant as the same one at the same place."""
    if len(boxes) == 1:
        return tuple(boxes)
    same: list[dict[float, float]] = []
    for axis in (0, 1):
        places: dict[float, float] = {}
        first = -inf
        for line in _lines(boxes, axis):
            if line - first > SEAM:
                first = line
            places[line] = first
        same.append(places)
    across, down = same
    return tuple(
        ((across[left], across[right]), (down[top], down[bottom]))
        for (left, right), (top, bottom) in boxes
    )


def _walls(boxes: Sequence[Box], axis: int) -> Iterable[Wall]:
    """The walls across `axis`: where one side of a line is covered and the other is not."""
    lines = _lines(boxes, axis)
    stretches = list(pairwise(_lines(boxes, 1 - axis)))
    beside = [-inf, *_middles(lines), inf]
    for at, (before, after) in zip(lines, pairwise(beside), strict=True):
        sides = [
            _covered(boxes, _spot(axis, before, middle))
            - _covered(boxes, _spot(axis, after, middle))
            for middle in ((low + high) / 2 for low, high in stretches)
        ]
        for facing, run in groupby(zip(sides, stretches, strict=True), itemgetter(0)):
            if facing:
                pieces = [stretch for _, stretch in run]
                yield Wall(axis, at, (pieces[0][0], pieces[-1][1]), facing)


def _lines(boxes: Sequence[Box], axis: int) -> list[float]:
    return sorted({edge for box in boxes for edge in box[axis]})


def _middles(lines: Sequence[float]) -> list[float]:
    return [(low + high) / 2 for low, high in pairwise(lines)]


def _covered(boxes: Sequence[Box], spot: Spot) -> bool:
    return any(
        all(low <= at <= high for (low, high), at in zip(box, spot, strict=True)) for box in boxes
    )


def _within(value: float, span: Span) -> float:
    return min(max(value, span[0]), span[1])


def _spot(axis: int, along: float, across: float) -> Spot:
    return (along, across) if axis == 0 else (across, along)
