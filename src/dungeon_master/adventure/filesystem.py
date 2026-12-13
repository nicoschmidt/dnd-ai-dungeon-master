"""`FileSystemAdventureRepository`: the port over a package directory (ADR-0003).

The package is checked with both layers of `validate-adventure` and held in
memory when it is opened, so a broken package is refused before a session
starts rather than halfway through an evening. A whole book is a few hundred
small files. Only images stay on disk until they are asked for.

The path is given to the constructor and known nowhere else in the engine.
"""

from pathlib import Path
from typing import BinaryIO

from .models import EncounterSetup
from .package import open_package
from .repository import UnknownContent, _Catalogue


class FileSystemAdventureRepository(_Catalogue):
    def __init__(self, root: Path) -> None:
        package = open_package(root)
        assert package.manifest is not None  # a package without one is refused
        super().__init__(
            manifest=package.manifest.model,
            locations=[e.model for e in package.of("location")],
            quests=[e.model for e in package.of("quest")],
            npcs=[e.model for e in package.of("npc")],
            monsters=[e.model for e in package.of("monster")],
            items=[e.model for e in package.of("item")],
            tables=[e.model for e in package.of("table")],
            rules=[e.model for e in package.of("rule")],
            handouts=[e.model for e in package.of("handout")],
            assets=[e.model for e in package.of("asset")],
        )
        self._images = {
            e.model.id: root / Path(e.file).parent / e.model.file for e in package.of("asset")
        }

    def open_asset(self, asset_id: str) -> BinaryIO:
        """The image, opened for reading. The caller closes it."""
        self.asset(asset_id)
        return self._images[asset_id].open("rb")

    def encounter_setup(self, encounter_id: str) -> EncounterSetup:
        raise UnknownContent(
            f"No encounter setup {encounter_id!r}: a package has none. Its encounters live in "
            "its locations, in an area or on the way there."
        )
