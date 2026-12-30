"""The port through which the engine reaches adventure content (ADR-0003).

The engine asks for content by identity and never knows where it is stored.
Two implementations: `InMemoryAdventureRepository` here, for tests and for
iteration 001's built-in fight, and `FileSystemAdventureRepository` in
`filesystem.py`, which reads a package directory. Both hold what they serve in
`_Catalogue`, so an id is looked up, and an unknown one refused, the same way.

Nested things — an area, a secret, a read-aloud block, an encounter — are
reached by their path, `old-mill/a3/trapdoor`, through `resolve`, which also
takes an entity's id. The paths come from the same walk the package checks
use (`paths.py`).
"""

import io
from collections.abc import Iterable, Sequence
from typing import BinaryIO, Protocol

from .models import (
    AssetEntry,
    EncounterSetup,
    Handout,
    Item,
    Location,
    Manifest,
    Monster,
    Npc,
    Quest,
    RandomTable,
    Rule,
)
from .paths import Nested, introduction, nested

Entity = Location | Quest | Npc | Monster | Item | RandomTable | Rule | Handout | AssetEntry


class UnknownContent(LookupError):
    """Asked for content the adventure does not have. The message names it."""


class AdventureRepository(Protocol):
    def manifest(self) -> Manifest: ...

    def locations(self) -> Sequence[Location]:
        """Every location, in the order of their ids."""
        ...

    def location(self, location_id: str) -> Location: ...

    def quests(self) -> Sequence[Quest]:
        """Every quest, in the order of their ids."""
        ...

    def quest(self, quest_id: str) -> Quest: ...

    def npc(self, npc_id: str) -> Npc: ...

    def monster(self, monster_id: str) -> Monster: ...

    def item(self, item_id: str) -> Item: ...

    def table(self, table_id: str) -> RandomTable: ...

    def rule(self, rule_id: str) -> Rule: ...

    def handout(self, handout_id: str) -> Handout: ...

    def handouts(self) -> Sequence[Handout]:
        """Every handout, in the order of their ids."""
        ...

    def assets(self) -> Sequence[AssetEntry]:
        """Every asset entry, in the order of their ids."""
        ...

    def asset(self, asset_id: str) -> AssetEntry:
        """The asset entry: what the image shows and who may see it."""
        ...

    def open_asset(self, asset_id: str) -> BinaryIO:
        """The image itself. Checks nothing: whether the table may see it is the caller's job."""
        ...

    def encounter_setup(self, encounter_id: str) -> EncounterSetup:
        """Iteration 001's fight. A package's encounters live in its locations."""
        ...

    def resolve(self, path: str) -> Nested | Entity:
        """What a path names: something a location holds or a block of the introduction,
        or, without a `/`, an entity.

        Raises `UnknownContent` naming the path when it names nothing.
        """
        ...


class _Catalogue:
    """Content held by id, and the lookups every implementation shares."""

    def __init__(
        self,
        *,
        manifest: Manifest | None,
        locations: Iterable[Location],
        quests: Iterable[Quest],
        npcs: Iterable[Npc],
        monsters: Iterable[Monster],
        items: Iterable[Item],
        tables: Iterable[RandomTable],
        rules: Iterable[Rule],
        handouts: Iterable[Handout],
        assets: Iterable[AssetEntry],
    ) -> None:
        self._manifest = manifest
        self._locations = {e.id: e for e in locations}
        self._quests = {e.id: e for e in quests}
        self._npcs = {e.id: e for e in npcs}
        self._monsters = {e.id: e for e in monsters}
        self._items = {e.id: e for e in items}
        self._tables = {e.id: e for e in tables}
        self._rules = {e.id: e for e in rules}
        self._handouts = {e.id: e for e in handouts}
        self._assets = {e.id: e for e in assets}
        self._paths = {n.path: n for loc in self._locations.values() for n in nested(loc)}
        if manifest is not None:
            self._paths |= {n.path: n for n in introduction(manifest)}

    def manifest(self) -> Manifest:
        if self._manifest is None:
            raise UnknownContent("This adventure has no manifest: it is built in, not a package.")
        return self._manifest

    def locations(self) -> Sequence[Location]:
        return sorted(self._locations.values(), key=lambda location: location.id)

    def location(self, location_id: str) -> Location:
        return _lookup(self._locations, "location", location_id)

    def quests(self) -> Sequence[Quest]:
        return sorted(self._quests.values(), key=lambda quest: quest.id)

    def quest(self, quest_id: str) -> Quest:
        return _lookup(self._quests, "quest", quest_id)

    def npc(self, npc_id: str) -> Npc:
        return _lookup(self._npcs, "NPC", npc_id)

    def monster(self, monster_id: str) -> Monster:
        return _lookup(self._monsters, "monster", monster_id)

    def item(self, item_id: str) -> Item:
        return _lookup(self._items, "item", item_id)

    def table(self, table_id: str) -> RandomTable:
        return _lookup(self._tables, "table", table_id)

    def rule(self, rule_id: str) -> Rule:
        return _lookup(self._rules, "rule", rule_id)

    def handout(self, handout_id: str) -> Handout:
        return _lookup(self._handouts, "handout", handout_id)

    def handouts(self) -> Sequence[Handout]:
        return sorted(self._handouts.values(), key=lambda handout: handout.id)

    def assets(self) -> Sequence[AssetEntry]:
        return sorted(self._assets.values(), key=lambda asset: asset.id)

    def asset(self, asset_id: str) -> AssetEntry:
        return _lookup(self._assets, "asset", asset_id)

    def resolve(self, path: str) -> Nested | Entity:
        if "/" in path:
            found = self._paths.get(path)
            if found is None:
                raise UnknownContent(self._unknown_path(path))
            return found
        entities: dict[str, dict[str, Entity]] = {
            "location": self._locations,
            "quest": self._quests,
            "NPC": self._npcs,
            "monster": self._monsters,
            "item": self._items,
            "table": self._tables,
            "rule": self._rules,
            "handout": self._handouts,
            "asset": self._assets,
        }
        named = {kind: held[path] for kind, held in entities.items() if path in held}
        if len(named) != 1:
            raise UnknownContent(
                f"{path!r} is the id of more than one kind: {', '.join(named)}. "
                "Look it up by its kind."
                if named
                else f"Nothing in this adventure has the id {path!r}."
            )
        return next(iter(named.values()))

    def _unknown_path(self, path: str) -> str:
        location = path.split("/")[0]
        if location not in self._locations:
            known = ", ".join(sorted(self._locations)) or "none"
            return f"No path {path!r}: no location {location!r} in this adventure. Known: {known}."
        known = ", ".join(p for p in self._paths if p.startswith(f"{location}/"))
        return f"No path {path!r} in this adventure. Paths in {location}: {known}."


class InMemoryAdventureRepository(_Catalogue):
    """Content held in memory: for tests, and for iteration 001's built-in fight."""

    def __init__(
        self,
        monsters: Iterable[Monster] = (),
        encounters: Iterable[EncounterSetup] = (),
        *,
        manifest: Manifest | None = None,
        locations: Iterable[Location] = (),
        quests: Iterable[Quest] = (),
        npcs: Iterable[Npc] = (),
        items: Iterable[Item] = (),
        tables: Iterable[RandomTable] = (),
        rules: Iterable[Rule] = (),
        handouts: Iterable[Handout] = (),
        assets: Iterable[tuple[AssetEntry, bytes]] = (),
    ) -> None:
        held_assets = list(assets)
        super().__init__(
            manifest=manifest,
            locations=locations,
            quests=quests,
            npcs=npcs,
            monsters=monsters,
            items=items,
            tables=tables,
            rules=rules,
            handouts=handouts,
            assets=[entry for entry, _ in held_assets],
        )
        self._images = {entry.id: image for entry, image in held_assets}
        self._encounters = {e.id: e for e in encounters}
        for encounter in self._encounters.values():
            if encounter.opponent_id not in self._monsters:
                raise UnknownContent(
                    f"Encounter {encounter.id!r} names opponent {encounter.opponent_id!r}, "
                    f"which this adventure does not have."
                )

    def open_asset(self, asset_id: str) -> BinaryIO:
        self.asset(asset_id)
        return io.BytesIO(self._images[asset_id])

    def encounter_setup(self, encounter_id: str) -> EncounterSetup:
        return _lookup(self._encounters, "encounter", encounter_id)


def _lookup[T](items: dict[str, T], kind: str, wanted: str) -> T:
    try:
        return items[wanted]
    except KeyError:
        known = ", ".join(sorted(items)) or "none"
        raise UnknownContent(f"No {kind} {wanted!r} in this adventure. Known: {known}.") from None
