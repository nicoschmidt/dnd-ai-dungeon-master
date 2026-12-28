"""Rooms made of boxes (#175): what is one shape, where its walls are, and the way to another."""

import pytest

from dungeon_master.session.shapes import Box, Shape, between, join


def box(x: float, y: float, w: float, h: float) -> Box:
    return (x, x + w), (y, y + h)


def shape(*boxes: Box) -> Shape:
    (one,) = join(boxes)
    return one


LONG, SHORT = box(0, 0, 4, 2), box(0, 2, 1, 3)
"""An L: the long part at the top, the short one below its left end."""


def outline(room: Shape) -> set[tuple]:
    return {wall.ends for wall in room.walls}


def way(a: Shape, b: Shape) -> tuple:
    gap, start, end = between(a, b)
    return round(gap, 6), start, end


# Which boxes are one shape.


def test_boxes_that_share_a_stretch_of_an_edge_have_one_outline() -> None:
    assert outline(shape(LONG, SHORT)) == {
        ((0, 0), (0, 5)),
        ((1, 2), (1, 5)),
        ((4, 0), (4, 2)),
        ((0, 0), (4, 0)),
        ((1, 2), (4, 2)),
        ((0, 5), (1, 5)),
    }


def test_boxes_that_overlap_have_the_same_outline_as_ones_that_touch() -> None:
    assert outline(shape(LONG, box(0, 0, 1, 5))) == outline(shape(LONG, SHORT))


def test_a_yard_around_a_house_has_walls_on_the_inside_too() -> None:
    ring = shape(box(0, 0, 3, 1), box(0, 2, 3, 1), box(0, 0, 1, 3), box(2, 0, 1, 3))

    assert len(ring.walls) == 8
    assert ((1, 1), (1, 2)) in outline(ring)


@pytest.mark.parametrize(
    "other",
    [box(5, 0, 1, 1), box(4, 2, 1, 1), box(4.01, 0, 1, 2)],
    ids=["apart", "only a corner", "a wall between them"],
)
def test_boxes_that_do_not_touch_stay_separate(other: Box) -> None:
    assert [room.boxes for room in join([LONG, other])] == [(LONG,), (other,)]


def test_a_later_box_can_join_two_earlier_ones() -> None:
    left, apart, right, bridge = box(0, 0, 1, 1), box(9, 9, 1, 1), box(2, 0, 1, 1), box(1, 0, 1, 1)

    assert [room.boxes for room in join([left, apart, right, bridge])] == [
        (left, right, bridge),
        (apart,),
    ]


@pytest.mark.parametrize("x", [0.31, 0.309, 0.311], ids=["float", "overlap", "gap"])
def test_edges_that_differ_by_rounding_are_the_same_edge(x: float) -> None:
    room = shape(box(0.2, 0.5, 0.11, 0.2), box(x, 0.6, 0.05, 0.1))

    assert len(room.walls) == 6
    assert room.boxes[0][0][1] == room.boxes[1][0][0]


def test_a_box_without_width_is_no_room() -> None:
    assert join([box(1, 1, 0, 1)]) == []


# The way from one to another.


def test_a_way_ends_at_the_part_that_is_nearest() -> None:
    below = shape(box(0, 5.5, 4, 1))

    assert way(shape(LONG, SHORT), below) == (0.5, (0.5, 5), (0.5, 5.5))


def test_a_way_into_the_corner_of_an_l_starts_at_its_wall() -> None:
    in_the_corner = shape(box(1.5, 2.1, 1, 1))

    assert way(shape(LONG, SHORT), in_the_corner) == (0.1, (2, 2), (2, 2.1))


def test_a_way_never_ends_where_two_boxes_of_a_yard_meet() -> None:
    yard = shape(box(0, 0, 5, 10), box(5, 0, 5, 10))
    beside_the_seam, across_the_seam = shape(box(5.5, 2, 1, 6)), shape(box(4, 1, 3, 3))

    assert way(yard, beside_the_seam) == (0, (6, 0), (6, 2))
    assert way(yard, across_the_seam) == (0, (5.5, 0), (5.5, 1))


def test_a_house_on_the_seam_of_a_yard_is_in_it() -> None:
    yard = shape(box(0, 0, 5, 10), box(5, 0, 5, 10))
    house = shape(box(4, 1, 3, 3))

    assert yard.holds(house)
    assert not house.holds(yard)
    assert not shape(LONG, SHORT).holds(shape(box(0, 0, 4, 5)))
