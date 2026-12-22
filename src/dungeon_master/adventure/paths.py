"""The paths of what a location holds: one walk, for the package checks and for the port.

`old-mill/a3` is area `a3` of location `old-mill`, `old-mill/a3/trapdoor` the
secret in it, `old-mill/a3/trapdoor/found` that secret's `on_discovery` block
(docs/adventure-package.md, Ids and references). The checks claim every path
this walk yields, and the port resolves a path from the same walk, so the two
cannot disagree about what a path names.
"""

from collections.abc import Collection, Iterator
from dataclasses import dataclass
from typing import Literal

from .models import Area, Connection, Encounter, Location, ReadAloud, Secret

NestedKind = Literal["area", "read-aloud block", "secret", "encounter"]


@dataclass(frozen=True)
class Nested:
    """Something a location holds, at its path."""

    path: str
    kind: NestedKind
    item: Area | ReadAloud | Secret | Encounter
    location: Location
    area: Area | None = None
    """The area it is in, for what an area holds."""
    secret: Secret | None = None
    """The secret it belongs to, for an `on_discovery` block."""


def nested(location: Location) -> Iterator[Nested]:
    """Everything the location holds, each at its path, in the package's order."""
    base = location.id
    for area in location.areas:
        yield Nested(f"{base}/{area.id}", "area", area, location)
    for block in location.arrival.read_aloud if location.arrival else ():
        yield Nested(f"{base}/{block.id}", "read-aloud block", block, location)
    for encounter in location.travel.encounters if location.travel else ():
        yield Nested(f"{base}/{encounter.id}", "encounter", encounter, location)
    for encounter in location.leaving_encounters:
        yield Nested(f"{base}/{encounter.id}", "encounter", encounter, location)
    for area in location.areas:
        prefix = f"{base}/{area.id}"
        for block in area.read_aloud:
            yield Nested(f"{prefix}/{block.id}", "read-aloud block", block, location, area)
        for secret in area.secrets:
            yield Nested(f"{prefix}/{secret.id}", "secret", secret, location, area)
            for block in secret.on_discovery:
                yield Nested(
                    f"{prefix}/{secret.id}/{block.id}",
                    "read-aloud block",
                    block,
                    location,
                    area,
                    secret,
                )
        for encounter in area.encounters:
            yield Nested(f"{prefix}/{encounter.id}", "encounter", encounter, location, area)


def with_article(noun: str) -> str:
    """The noun with its indefinite article, for messages: an area, a secret."""
    return f"{'an' if noun[0] in 'aeiou' else 'a'} {noun}"


def secret_path(location: str, area: str, ref: str) -> str:
    """A connection's `secret` in full: a bare id is in this area, `a3/trapdoor` in the location."""
    parts = ref.split("/")
    if len(parts) == 1:
        return f"{location}/{area}/{ref}"
    if len(parts) == 2:
        return f"{location}/{ref}"
    return ref


def known_connections(
    location: Location, revealed: Collection[str]
) -> list[tuple[Area, Connection]]:
    """The connections the party knows, with the area each leaves from.

    A connection without a `secret` is known from the start; one with a
    `secret` once that secret is among the `revealed` paths.
    """
    return [
        (area, connection)
        for area in location.areas
        for connection in area.connections
        if connection.secret is None
        or secret_path(location.id, area.id, connection.secret) in revealed
    ]
