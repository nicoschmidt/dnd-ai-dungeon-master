"""The adventures the table can choose from: every package in one directory.

A package is a directory with an `adventure.json`, either directly below the
configured directory or in a `package/` below an adventure's own directory,
as in `<adventure>/package/`. An adventure is known by the name of its
directory, which is there and unique even when its package is broken.

Nothing is kept between calls: a package corrected or added while the backend
runs is found the next time the list is asked for.
"""

import logging
from dataclasses import dataclass
from pathlib import Path

from .filesystem import FileSystemAdventureRepository
from .models import Location
from .package import MANIFEST, PackageRefused
from .repository import AdventureRepository, UnknownContent

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Offer:
    """An adventure as the start screen lists it. Without scenes, it cannot be played."""

    id: str
    title: str
    from_beginning: bool
    """Whether the location the adventure starts in is one of the scenes."""
    scenes: tuple[Location, ...]


def playable(location: Location) -> bool:
    """Whether there is anything to play: an arrival or an area."""
    return location.arrival is not None or bool(location.areas)


def title(id: str, opened: AdventureRepository | PackageRefused) -> str:
    if isinstance(opened, PackageRefused):
        return opened.title or id
    return opened.manifest().title


def offer(id: str, opened: AdventureRepository | PackageRefused) -> Offer:
    """What the start screen offers of one adventure `open_all` found."""
    if isinstance(opened, PackageRefused):
        return Offer(id, title(id, opened), from_beginning=False, scenes=())
    scenes = tuple(location for location in opened.locations() if playable(location))
    if not scenes:
        logger.warning("Adventure %r has no location with an arrival or areas.", id)
    return Offer(
        id,
        title(id, opened),
        from_beginning=any(scene.id == opened.manifest().start for scene in scenes),
        scenes=scenes,
    )


class AdventureLibrary:
    """`directory` holds the packages; without one, the library is empty."""

    def __init__(self, directory: Path | None) -> None:
        self._directory = directory

    def open_all(self) -> dict[str, AdventureRepository | PackageRefused]:
        """Every adventure in the directory, or why it was refused, which the log has too."""
        opened: dict[str, AdventureRepository | PackageRefused] = {}
        for id in self._packages():
            try:
                opened[id] = self.open(id)
            except PackageRefused as refused:
                logger.warning("%s", refused)
                opened[id] = refused
        return opened

    def open(self, adventure_id: str) -> AdventureRepository:
        """The adventure. Raises `UnknownContent`, or `PackageRefused` when it is broken."""
        package = self._packages().get(adventure_id)
        if package is None:
            raise UnknownContent(f"No adventure {adventure_id!r} in {self._directory}.")
        return FileSystemAdventureRepository(package)

    def _packages(self) -> dict[str, Path]:
        if self._directory is None:
            return {}
        return {
            entry.name: package
            for entry in sorted(self._directory.iterdir())
            for package in (entry, entry / "package")
            if (package / MANIFEST).is_file()
        }
