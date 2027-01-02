"""Read an adventure package from disk, and check what JSON Schema cannot.

Two layers, as `docs/adventure-package.md` specifies them:

1. `load_package` reads every file and validates it against the model of its
   kind — the source the JSON Schema under `schemas/adventure/v1/` is
   generated from, so the two cannot disagree. It refuses a package whose
   `schema_version` this loader does not read, before reading anything else.
2. `check_package` checks the package as a whole: every file name equals its
   id, every reference resolves, every asset's image exists, every table's
   rows cover its die exactly once, and quest availability has no cycle.

Both collect findings rather than stopping at the first, so one run names
everything that is wrong. A finding names the file, relative to the package.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from .models import (
    SCHEMA_VERSION,
    Area,
    AreaGiver,
    AssetEntry,
    AvailableAfter,
    Encounter,
    Handout,
    Item,
    Location,
    Manifest,
    Monster,
    Npc,
    NpcGiver,
    PerCharacter,
    Quest,
    RandomTable,
    Rule,
)
from ..rules.dice import parse_dice
from .paths import introduction, nested, secret_path, with_article

MANIFEST = "adventure.json"



# Directory → the model of the files in it, in the order they are read.
ENTITY_KINDS: dict[str, type[BaseModel]] = {
    "locations": Location,
    "quests": Quest,
    "npcs": Npc,
    "monsters": Monster,
    "items": Item,
    "tables": RandomTable,
    "rules": Rule,
    "handouts": Handout,
}

# Asset directory → the asset kinds that live in it.
ASSET_DIRS: dict[str, frozenset[str]] = {
    "maps": frozenset({"map"}),
    "portraits": frozenset({"portrait"}),
    "art": frozenset({"illustration", "handout", "legend", "cover"}),
}

Kind = Literal[
    "location", "quest", "npc", "monster", "item", "table", "rule", "handout", "asset"
]

_SINGULAR: dict[str, Kind] = {
    "locations": "location",
    "quests": "quest",
    "npcs": "npc",
    "monsters": "monster",
    "items": "item",
    "tables": "table",
    "rules": "rule",
    "handouts": "handout",
}


@dataclass(frozen=True)
class Finding:
    file: str
    message: str

    def __str__(self) -> str:
        return f"{self.file}: {self.message}"


@dataclass(frozen=True)
class Entry[T]:
    """One file of the package: its path relative to the package, and its content."""

    file: str
    model: T

    @property
    def stem(self) -> str:
        return Path(self.file).stem


@dataclass
class AdventurePackage:
    root: Path
    manifest: Entry[Manifest] | None = None
    entities: dict[Kind, list[Entry]] = field(default_factory=dict)
    # Files in assets/ that are not a sidecar: the images.
    asset_files: list[str] = field(default_factory=list)

    def of(self, kind: Kind) -> list[Entry]:
        return self.entities.get(kind, [])


@dataclass
class LoadResult:
    package: AdventurePackage
    findings: list[Finding]


# Layer 1: read and validate every file.


def schema_version_problem(version: str) -> str | None:
    """Why this loader cannot read a package of that version, or None if it can."""
    major, minor = (int(part) for part in version.split("."))
    own_major, own_minor = (int(part) for part in SCHEMA_VERSION.split("."))
    if major != own_major:
        return (
            f"schema_version {version} has major version {major}; "
            f"this loader reads {own_major}.x only"
        )
    if minor > own_minor:
        return (
            f"schema_version {version} is newer than this loader's {SCHEMA_VERSION}; "
            "update the engine"
        )
    return None


def load_package(root: Path) -> LoadResult:
    package = AdventurePackage(root=root)
    findings: list[Finding] = []

    manifest_path = root / MANIFEST
    if not manifest_path.is_file():
        return LoadResult(package, [Finding(MANIFEST, "missing: every package has a manifest")])
    raw = _read_json(root, manifest_path, findings)
    if raw is None:
        return LoadResult(package, findings)
    version = raw.get("schema_version") if isinstance(raw, dict) else None
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+", version):
        findings.append(Finding(MANIFEST, "schema_version is missing or not MAJOR.MINOR"))
        return LoadResult(package, findings)
    if problem := schema_version_problem(version):
        findings.append(Finding(MANIFEST, f"{problem}. Nothing else was checked."))
        return LoadResult(package, findings)
    manifest = _validate(Manifest, raw, MANIFEST, findings)
    if manifest is not None:
        package.manifest = Entry(MANIFEST, manifest)

    for entry in sorted(root.iterdir()):
        if entry.name.startswith(".") or entry.name == MANIFEST:
            continue
        if entry.name == "assets" and entry.is_dir():
            _load_assets(root, entry, package, findings)
        elif entry.name in ENTITY_KINDS and entry.is_dir():
            kind = _SINGULAR[entry.name]
            model = ENTITY_KINDS[entry.name]
            for file in _files(entry):
                relative = _relative(root, file)
                if file.suffix != ".json":
                    findings.append(Finding(relative, "not a .json file"))
                    continue
                raw = _read_json(root, file, findings)
                if raw is not None and (loaded := _validate(model, raw, relative, findings)):
                    package.entities.setdefault(kind, []).append(Entry(relative, loaded))
        else:
            expected = ", ".join([MANIFEST, *ENTITY_KINDS, "assets"])
            findings.append(
                Finding(_relative(root, entry), f"not part of a package; expected {expected}")
            )
    return LoadResult(package, findings)


def _load_assets(
    root: Path, assets: Path, package: AdventurePackage, findings: list[Finding]
) -> None:
    for directory in sorted(assets.iterdir()):
        if directory.name.startswith("."):
            continue
        if directory.name not in ASSET_DIRS or not directory.is_dir():
            findings.append(
                Finding(
                    _relative(root, directory),
                    f"not an asset directory; expected {', '.join(ASSET_DIRS)}",
                )
            )
            continue
        for file in _files(directory):
            relative = _relative(root, file)
            if file.suffix != ".json":
                package.asset_files.append(relative)
                continue
            raw = _read_json(root, file, findings)
            if raw is not None and (loaded := _validate(AssetEntry, raw, relative, findings)):
                package.entities.setdefault("asset", []).append(Entry(relative, loaded))


def _files(directory: Path) -> list[Path]:
    return sorted(p for p in directory.iterdir() if not p.name.startswith("."))


def _relative(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _read_json(root: Path, path: Path, findings: list[Finding]) -> object | None:
    relative = _relative(root, path)
    if path.is_dir():
        findings.append(Finding(relative, "a directory where a file was expected"))
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        findings.append(Finding(relative, "not UTF-8"))
    except json.JSONDecodeError as error:
        findings.append(
            Finding(relative, f"not JSON: {error.msg}, line {error.lineno} column {error.colno}")
        )
    return None


def _validate[M: BaseModel](
    model: type[M], raw: object, relative: str, findings: list[Finding]
) -> M | None:
    try:
        return model.model_validate(raw)
    except ValidationError as error:
        for problem in error.errors():
            where = _location(problem["loc"])
            findings.append(Finding(relative, f"{where}: {problem['msg']}" if where else problem["msg"]))
        return None


def _location(loc: tuple) -> str:
    """`areas[0].secrets[1].check.dc` from Pydantic's location tuple."""
    out = ""
    for part in loc:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}" if out else str(part)
    return out


# Layer 2: the package as a whole.


def check_package(package: AdventurePackage) -> list[Finding]:
    return _Checker(package).run()


class _Checker:
    def __init__(self, package: AdventurePackage) -> None:
        self.package = package
        self.findings: list[Finding] = []
        self.ids: dict[Kind, dict[str, Entry]] = {}
        # Every addressable path — the introduction's blocks, and what is below a
        # location: areas, read-aloud blocks, secrets, encounters — with what it is.
        self.paths: dict[str, str] = {}
        self.introduction: dict[str, str] = {}

    def run(self) -> list[Finding]:
        self._index()
        manifest = self.package.manifest
        if manifest is not None:
            self._manifest(manifest)
        for entry in self.package.of("location"):
            self._location(entry)
        for entry in self.package.of("quest"):
            self._quest(entry)
        self._quest_cycles()
        for entry in self.package.of("handout"):
            self._ref_asset(entry, entry.model.asset, "asset", None)
        for entry in self.package.of("npc"):
            npc: Npc = entry.model
            self._ref_place(entry, npc.home, "home")
            self._ref(entry, npc.stat_block, "monster", "stat_block")
            self._ref_asset(entry, npc.portrait, "portrait", {"portrait"})
        for entry in self.package.of("monster"):
            self._ref_asset(entry, entry.model.portrait, "portrait", {"portrait"})
            self._attacks(entry)
        for entry in self.package.of("table"):
            self._table(entry)
        for entry in self.package.of("rule"):
            for i, table in enumerate(entry.model.tables):
                self._ref(entry, table, "table", f"tables[{i}]")
            for i, monster in enumerate(entry.model.monsters):
                self._ref(entry, monster, "monster", f"monsters[{i}]")
        for entry in self.package.of("asset"):
            self._asset(entry)
        self._orphan_images()
        return self.findings

    def add(self, file: str, message: str) -> None:
        self.findings.append(Finding(file, message))

    # Ids and paths.

    def _index(self) -> None:
        for kind, entries in self.package.entities.items():
            known = self.ids.setdefault(kind, {})
            for entry in entries:
                if entry.model.id != entry.stem:
                    self.add(entry.file, f"id {entry.model.id!r} differs from the file name")
                if entry.model.id in known:
                    self.add(
                        entry.file,
                        f"id {entry.model.id!r} is also the id of {known[entry.model.id].file}",
                    )
                    continue
                known[entry.model.id] = entry
        manifest = self.package.manifest
        if manifest is not None:
            self._unique(manifest.file, [b.id for b in manifest.model.introduction], "introduction")
            self.introduction = {i.path: i.kind for i in introduction(manifest.model)}
            self.paths.update(self.introduction)
        for entry in self.package.of("location"):
            self._location_paths(entry)

    def _location_paths(self, entry: Entry[Location]) -> None:
        own = dict(self.introduction)  # a location may be called "introduction"
        for item in nested(entry.model):
            if item.path in own:
                both = f"{with_article(own[item.path])} and {with_article(item.kind)}"
                self.add(entry.file, f"{item.path} is both {both}")
            else:
                own[item.path] = item.kind
        self.paths.update(own)

    def _unique(self, file: str, ids: list[str], what: str) -> None:
        seen: set[str] = set()
        for id in ids:
            if id in seen:
                self.add(file, f"{what}: id {id!r} is used twice")
            seen.add(id)

    # References.

    def _ref(self, entry: Entry, ref: str | None, kind: Kind, where: str) -> None:
        if ref is not None and ref not in self.ids.get(kind, {}):
            self.add(entry.file, f"{where}: no {kind} {ref!r} in this package")

    def _ref_asset(
        self, entry: Entry, ref: str | None, where: str, kinds: set[str] | None
    ) -> None:
        if ref is None:
            return
        asset = self.ids.get("asset", {}).get(ref)
        if asset is None:
            self.add(entry.file, f"{where}: no asset {ref!r} in this package")
        elif kinds is not None and asset.model.kind not in kinds:
            wanted = " or ".join(sorted(kinds))
            self.add(entry.file, f"{where}: asset {ref!r} is a {asset.model.kind}, not a {wanted}")

    def _ref_place(self, entry: Entry, ref: str | None, where: str) -> None:
        """A location, or an area of one: `crow-creek` or `crow-creek/town-hall`."""
        if ref is None:
            return
        parts = ref.split("/")
        if len(parts) == 1:
            self._ref(entry, ref, "location", where)
        elif len(parts) == 2:
            self._ref_area(entry, ref, where)
        else:
            self.add(entry.file, f"{where}: {ref!r} is neither a location nor an area of one")

    def _ref_area(self, entry: Entry, ref: str, where: str) -> None:
        """`<location>/<area>`, the full form."""
        if "/" not in ref or ref.count("/") != 1:
            self.add(entry.file, f"{where}: {ref!r} is not <location>/<area>")
        elif ref.split("/")[0] not in self.ids.get("location", {}):
            self.add(entry.file, f"{where}: no location {ref.split('/')[0]!r} in this package")
        elif self.paths.get(ref) != "area":
            self.add(entry.file, f"{where}: no area {ref!r} in this package")

    def _ref_any(self, entry: Entry, ref: str | None, where: str) -> None:
        """An entity of any kind, or a path into a location."""
        if ref is None:
            return
        if "/" in ref:
            if ref not in self.paths:
                self.add(entry.file, f"{where}: {ref!r} names nothing in this package")
        elif not any(ref in ids for ids in self.ids.values()):
            self.add(entry.file, f"{where}: {ref!r} names nothing in this package")

    # Per kind.

    def _manifest(self, entry: Entry[Manifest]) -> None:
        manifest = entry.model
        self._ref(entry, manifest.start, "location", "start")
        self._ref_asset(entry, manifest.cover, "cover", {"cover"})
        self._ref_asset(entry, manifest.map_legend, "map_legend", {"legend"})
        for i, ref in enumerate(manifest.overview_maps):
            self._ref_asset(entry, ref, f"overview_maps[{i}]", {"map"})

    def _location(self, entry: Entry[Location]) -> None:
        location = entry.model
        if location.map_position:
            self._ref_asset(entry, location.map_position.map, "map_position.map", {"map"})
        for i, exit in enumerate(location.exits):
            self._ref_place(entry, exit.to, f"exits[{i}].to")
        for i, ref in enumerate(location.maps):
            self._ref_asset(entry, ref, f"maps[{i}]", {"map"})
        for i, table in enumerate(location.tables):
            self._ref(entry, table, "table", f"tables[{i}]")
        if location.tables and self._declares_before("1.4"):
            self.add(entry.file, "tables: a location's tables need schema_version 1.4")
        if location.travel:
            self._encounters(entry, location.travel.encounters, "travel.encounters")
        for a, area in enumerate(location.areas):
            self._area(entry, area, f"areas[{a}]")
        self._encounters(entry, location.leaving_encounters, "leaving_encounters")
        if location.leaving_encounters and self._declares_before("1.2"):
            self.add(
                entry.file, "leaving_encounters: encounters when leaving need schema_version 1.2"
            )

    def _area(self, entry: Entry[Location], area: Area, where: str) -> None:
        location = entry.model.id
        for r, region in enumerate(area.region):
            self._ref_asset(entry, region.map, f"{where}.region[{r}].map", {"map"})
        if len(area.region) > 1 and self._declares_before("1.2"):
            self.add(entry.file, f"{where}.region: several regions need schema_version 1.2")
        for c, connection in enumerate(area.connections):
            at = f"{where}.connections[{c}]"
            to = connection.to if "/" in connection.to else f"{location}/{connection.to}"
            if to.split("/")[0] != location:
                self.add(entry.file, f"{at}.to: {connection.to!r} is in another location; use exits")
            elif self.paths.get(to) != "area":
                self.add(entry.file, f"{at}.to: no area {connection.to!r} in {location}")
            if connection.direction is not None and self._declares_before("1.3"):
                self.add(
                    entry.file, f"{at}.direction: a connection's direction needs schema_version 1.3"
                )
            if connection.secret is not None:
                secret = secret_path(location, area.id, connection.secret)
                if self.paths.get(secret) != "secret":
                    self.add(entry.file, f"{at}.secret: no secret {connection.secret!r}")
        for i, npc in enumerate(area.npcs):
            self._ref(entry, npc, "npc", f"{where}.npcs[{i}]")
        self._encounters(entry, area.encounters, f"{where}.encounters")
        for t, treasure in enumerate(area.treasure):
            for i, item in enumerate(treasure.items):
                self._ref(entry, item, "item", f"{where}.treasure[{t}].items[{i}]")


    def _encounters(self, entry: Entry, encounters: tuple[Encounter, ...], where: str) -> None:
        for e, encounter in enumerate(encounters):
            lists = [(f"{where}[{e}].opponents", encounter.opponents)]
            lists += [
                (f"{where}[{e}].scaling[{s}].opponents", scaling.opponents)
                for s, scaling in enumerate(encounter.scaling)
            ]
            for at, opponents in lists:
                for o, opponent in enumerate(opponents):
                    self._ref(entry, opponent.monster, "monster", f"{at}[{o}].monster")
                    self._ref(entry, opponent.seen_as, "monster", f"{at}[{o}].seen_as")
                    if opponent.seen_as == opponent.monster:
                        self.add(entry.file, f"{at}[{o}].seen_as: a disguise is another monster")
                    if opponent.seen_as is not None and self._declares_before("1.4"):
                        self.add(
                            entry.file,
                            f"{at}[{o}].seen_as: an opponent in disguise needs schema_version 1.4",
                        )
                    if isinstance(opponent.count, PerCharacter) and self._declares_before("1.1"):
                        self.add(
                            entry.file,
                            f"{at}[{o}].count: a count per character needs schema_version 1.1",
                        )
                    if isinstance(opponent.count, str):
                        dice, _, modifier = parse_dice(opponent.count)
                        if dice + modifier < 1:
                            self.add(
                                entry.file,
                                f"{at}[{o}].count: {opponent.count} can roll no opponent at all",
                            )

    def _declares_before(self, version: str) -> bool:
        """Whether the manifest declares a schema version older than ``version``."""
        manifest = self.package.manifest
        if manifest is None:
            return False
        declared = tuple(int(part) for part in manifest.model.schema_version.split("."))
        return declared < tuple(int(part) for part in version.split("."))

    def _attacks(self, entry: Entry[Monster]) -> None:
        for i, action in enumerate(entry.model.actions):
            if action.attack and action.attack.further_damage and self._declares_before("1.5"):
                self.add(
                    entry.file,
                    f"actions[{i}].attack.further_damage: damage of a second type needs "
                    "schema_version 1.5",
                )

    def _quest(self, entry: Entry[Quest]) -> None:
        quest = entry.model
        if isinstance(quest.giver, NpcGiver):
            self._ref(entry, quest.giver.npc, "npc", "giver.npc")
        elif isinstance(quest.giver, AreaGiver):
            self._ref_area(entry, quest.giver.area, "giver.area")
        if isinstance(quest.availability, AvailableAfter):
            for i, ref in enumerate(quest.availability.after):
                self._ref(entry, ref, "quest", f"availability.after[{i}]")
            self._at_least(entry, quest.availability)
        for i, ref in enumerate(quest.targets):
            self._ref_place(entry, ref, f"targets[{i}]")
        self._ref(entry, quest.handout, "handout", "handout")

    def _at_least(self, entry: Entry[Quest], availability: AvailableAfter) -> None:
        at_least, others = availability.at_least, len(set(availability.after))
        if at_least is None:
            return
        if not 1 <= at_least <= others:
            self.add(
                entry.file,
                f"availability.at_least: {at_least} is not between 1 and the number of quests in "
                f"after, {others}",
            )
        if self._declares_before("1.6"):
            self.add(
                entry.file, "availability.at_least: some of several quests need schema_version 1.6"
            )

    def _quest_cycles(self) -> None:
        quests = self.ids.get("quest", {})
        after = {
            id: [q for q in e.model.availability.after if q in quests]
            for id, e in quests.items()
            if isinstance(e.model.availability, AvailableAfter)
        }
        reported: set[frozenset[str]] = set()
        done: set[str] = set()

        def visit(id: str, trail: list[str]) -> None:
            if id in trail:
                cycle = trail[trail.index(id) :]
                if frozenset(cycle) not in reported:
                    reported.add(frozenset(cycle))
                    chain = " → ".join([*cycle, id])
                    self.add(quests[id].file, f"availability never comes: {chain}")
                return
            if id in done:
                return
            for needed in after.get(id, []):
                visit(needed, [*trail, id])
            done.add(id)

        for id in sorted(after):
            visit(id, [])

    def _table(self, entry: Entry[RandomTable]) -> None:
        table = entry.model
        if table.each_row_once and self._declares_before("1.4"):
            self.add(entry.file, "each_row_once: rows that come up once need schema_version 1.4")
        count, sides, modifier = parse_dice(table.dice)
        low, high = count + modifier, count * sides + modifier
        covered: dict[int, int] = {}
        for i, row in enumerate(table.rows):
            first, last = row.range
            if first > last:
                self.add(entry.file, f"rows[{i}].range: {first} is above {last}")
                continue
            if first < low or last > high:
                self.add(
                    entry.file,
                    f"rows[{i}].range: {first}–{last} lies outside {table.dice} ({low}–{high})",
                )
            for result in range(first, last + 1):
                covered[result] = covered.get(result, 0) + 1
            self._ref_any(entry, row.ref, f"rows[{i}].ref")
        missing = [r for r in range(low, high + 1) if r not in covered]
        twice = [r for r in range(low, high + 1) if covered.get(r, 0) > 1]
        if missing:
            self.add(entry.file, f"no row for {_results(missing)} of {table.dice}")
        if twice:
            self.add(entry.file, f"more than one row for {_results(twice)} of {table.dice}")

    def _asset(self, entry: Entry[AssetEntry]) -> None:
        asset = entry.model
        directory = Path(entry.file).parent
        if not (self.package.root / directory / asset.file).is_file():
            self.add(entry.file, f"file: {asset.file} does not exist beside this entry")
        if Path(asset.file).stem != asset.id:
            self.add(entry.file, f"file: {asset.file} is not named after the id {asset.id!r}")
        allowed = ASSET_DIRS.get(directory.name, frozenset())
        if asset.kind not in allowed:
            self.add(entry.file, f"kind: a {asset.kind} does not belong in assets/{directory.name}/")
        self._ref_any(entry, asset.shows, "shows")

    def _orphan_images(self) -> None:
        described = {
            (Path(e.file).parent / e.model.file).as_posix() for e in self.package.of("asset")
        }
        for file in self.package.asset_files:
            if file not in described:
                self.add(file, "an image without an asset entry beside it")


def _results(results: list[int]) -> str:
    """`3, 5–7`: runs of consecutive results collapsed."""
    runs: list[list[int]] = []
    for result in results:
        if runs and result == runs[-1][-1] + 1:
            runs[-1].append(result)
        else:
            runs.append([result])
    return ", ".join(str(r[0]) if len(r) == 1 else f"{r[0]}–{r[-1]}" for r in runs)


def validate_package(root: Path) -> list[Finding]:
    """Both layers: every finding the package has. Empty when it is valid."""
    loaded = load_package(root)
    return loaded.findings + check_package(loaded.package)


class PackageRefused(Exception):
    """A package the engine will not open. The message names the directory and every finding."""

    def __init__(
        self,
        root: Path,
        findings: list[Finding],
        reason: str | None = None,
        *,
        title: str | None = None,
    ) -> None:
        self.root = root
        self.findings = findings
        self.title = title  # the adventure's, when at least its manifest can be read
        if reason is None:
            reason = f"{len(findings)} finding(s). Run validate-adventure on it for the same list"
        lines = [f"The adventure package in {root} was refused: {reason}."]
        lines += [f"  {f}" for f in findings]
        super().__init__("\n".join(lines))


def open_package(root: Path) -> AdventurePackage:
    """The package, checked with both layers, or `PackageRefused` naming every finding."""
    if not root.is_dir():
        raise PackageRefused(root, [], "it is not a directory")
    loaded = load_package(root)
    findings = loaded.findings + check_package(loaded.package)
    if findings:
        manifest = loaded.package.manifest
        raise PackageRefused(root, findings, title=manifest.model.title if manifest else None)
    return loaded.package
