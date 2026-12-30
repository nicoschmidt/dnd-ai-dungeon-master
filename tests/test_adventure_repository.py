"""The AdventureRepository port over a package: both implementations (#86, ADR-0003).

One set of contract tests runs against the filesystem implementation and the
in-memory one, both holding the example package in
`tests/fixtures/the-old-mill/` (original content, see its PROVENANCE.md).
"""

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from fakes import FixedDice

from dungeon_master.adventure.builtin import ITERATION_001, iteration_001_repository
from dungeon_master.adventure.filesystem import FileSystemAdventureRepository
from dungeon_master.adventure.models import AssetEntry, Location, Monster, Npc
from dungeon_master.adventure.package import PackageRefused, load_package
from dungeon_master.adventure.paths import Nested, nested
from dungeon_master.adventure.repository import (
    AdventureRepository,
    InMemoryAdventureRepository,
    UnknownContent,
)
from dungeon_master.journal import Journal
from dungeon_master.session.party import Character
from dungeon_master.session.state import SessionState
from dungeon_master.tools.toolbox import ToolBox

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"


def in_memory(root: Path) -> InMemoryAdventureRepository:
    """The example package handed to the in-memory implementation, image bytes included."""
    package = load_package(root).package

    def models(kind):
        return [e.model for e in package.of(kind)]

    assert package.manifest is not None
    return InMemoryAdventureRepository(
        models("monster"),
        manifest=package.manifest.model,
        locations=models("location"),
        quests=models("quest"),
        npcs=models("npc"),
        items=models("item"),
        tables=models("table"),
        rules=models("rule"),
        handouts=models("handout"),
        assets=[
            (e.model, (root / Path(e.file).parent / e.model.file).read_bytes())
            for e in package.of("asset")
        ],
    )


IMPLEMENTATIONS: dict[str, Callable[[Path], AdventureRepository]] = {
    "filesystem": FileSystemAdventureRepository,
    "in-memory": in_memory,
}


@pytest.fixture(params=IMPLEMENTATIONS.values(), ids=IMPLEMENTATIONS.keys())
def repository(request) -> AdventureRepository:
    return request.param(EXAMPLE)


# The contract: every kind of content by its id.


def test_the_manifest(repository: AdventureRepository) -> None:
    manifest = repository.manifest()

    assert (manifest.id, manifest.title, manifest.start) == ("the-old-mill", "The Old Mill", "crow-creek")


def test_a_location_with_its_areas(repository: AdventureRepository) -> None:
    mill = repository.location("old-mill")

    assert mill.name == "The Old Mill"
    assert [a.id for a in mill.areas] == ["a1", "a2", "a3", "a4", "a5"]
    assert mill.areas[2].secrets[0].id == "trapdoor"


@pytest.mark.parametrize(
    ("method", "id", "name"),
    [
        ("quest", "silence-the-mill", "Silence the Mill"),
        ("npc", "mayor-hollin", "Mayor Hollin"),
        ("monster", "mill-rat", "Mill Rat"),
        ("item", "lantern-of-truth", "Lantern of Truth"),
        ("table", "crow-creek-rumours", "Rumours in Crow Creek"),
        ("rule", "rumours-at-the-kettle", "Rumours at the Kettle"),
        ("handout", "notice-old-mill", "Notice on the board"),
    ],
)
def test_every_kind_of_entity_by_its_id(
    repository: AdventureRepository, method: str, id: str, name: str
) -> None:
    entity = getattr(repository, method)(id)

    assert (entity.id, entity.name) == (id, name)


def test_an_asset_entry_and_its_image(repository: AdventureRepository) -> None:
    entry = repository.asset("old-mill-map")

    assert (entry.kind, entry.visibility, entry.file) == ("map", "gm", "old-mill-map.svg")
    with repository.open_asset("old-mill-map") as image:
        assert image.read() == (EXAMPLE / "assets" / "maps" / "old-mill-map.svg").read_bytes()


def test_a_monster_from_the_package_serves_the_rules_core(repository: AdventureRepository) -> None:
    rat = repository.monster("mill-rat")

    assert rat.dexterity_modifier == 2
    assert rat.attack("bite").damage_sides == 4


@pytest.mark.parametrize(
    ("method", "wanted", "message"),
    [
        (
            "location",
            "old-barn",
            "No location 'old-barn' in this adventure. Known: crow-creek, old-mill.",
        ),
        ("npc", "baker", "No NPC 'baker' in this adventure. Known: mayor-hollin, miller-tobin."),
        (
            "monster",
            "owlbear",
            "No monster 'owlbear' in this adventure. Known: mill-rat, old-dough, "
            "rat-keeper, villager.",
        ),
        ("asset", "portrait-tobin", "No asset 'portrait-tobin' in this adventure. Known: cover, "),
        ("open_asset", "portrait-tobin", "No asset 'portrait-tobin' in this adventure."),
    ],
)
def test_an_unknown_id_is_refused_naming_it_and_the_known_ones(
    repository: AdventureRepository, method: str, wanted: str, message: str
) -> None:
    with pytest.raises(UnknownContent) as refused:
        getattr(repository, method)(wanted)

    assert str(refused.value).startswith(message)


# Paths (#89): what a location holds, and entities, by one lookup.


@pytest.mark.parametrize(
    ("path", "kind", "id"),
    [
        ("old-mill/a3", "area", "a3"),
        ("old-mill/a3/trapdoor", "secret", "trapdoor"),
        ("old-mill/a3/enter", "read-aloud block", "enter"),
        ("old-mill/a3/trapdoor/found", "read-aloud block", "found"),
        ("old-mill/arrival", "read-aloud block", "arrival"),
        ("old-mill/a3/rats", "encounter", "rats"),
        ("old-mill/angry-villagers", "encounter", "angry-villagers"),
    ],
)
def test_a_path_resolves_to_what_it_names(
    repository: AdventureRepository, path: str, kind: str, id: str
) -> None:
    found = repository.resolve(path)

    assert isinstance(found, Nested)
    assert (found.path, found.kind, found.item.id, found.location.id) == (
        path,
        kind,
        id,
        "old-mill",
    )


def test_a_block_of_the_introduction_resolves_without_a_location(
    repository: AdventureRepository,
) -> None:
    found = repository.resolve("introduction/intro")

    assert isinstance(found, Nested)
    assert (found.kind, found.item) == (
        "read-aloud block",
        repository.manifest().introduction[0],
    )
    assert found.location is None


def test_the_locations_come_in_the_order_of_their_ids(repository: AdventureRepository) -> None:
    assert [location.id for location in repository.locations()] == ["crow-creek", "old-mill"]


def test_the_quests_come_in_the_order_of_their_ids(repository: AdventureRepository) -> None:
    assert [q.id for q in repository.quests()] == ["silence-the-mill", "the-millers-debt"]


def test_an_on_discovery_block_knows_its_secret_and_area(repository: AdventureRepository) -> None:
    found = repository.resolve("old-mill/a3/trapdoor/found")

    assert isinstance(found, Nested)
    assert (found.area.id, found.secret.id) == ("a3", "trapdoor")


@pytest.mark.parametrize(
    ("id", "kind"),
    [
        ("old-mill", Location),
        ("miller-tobin", Npc),
        ("mill-rat", Monster),
        ("old-mill-map", AssetEntry),
    ],
)
def test_an_entity_id_resolves_to_the_entity(
    repository: AdventureRepository, id: str, kind: type
) -> None:
    entity = repository.resolve(id)

    assert isinstance(entity, kind) and entity.id == id


@pytest.mark.parametrize(
    ("path", "message"),
    [
        ("old-mill/a9", "No path 'old-mill/a9' in this adventure. Paths in old-mill: old-mill/a1,"),
        ("old-mill/a3/trapdoor/gone", "No path 'old-mill/a3/trapdoor/gone' in this adventure."),
        ("old-barn/a1", "No path 'old-barn/a1': no location 'old-barn' in this adventure."),
        ("owlbear", "Nothing in this adventure has the id 'owlbear'."),
    ],
)
def test_an_unknown_path_is_refused_naming_it(
    repository: AdventureRepository, path: str, message: str
) -> None:
    with pytest.raises(UnknownContent) as refused:
        repository.resolve(path)

    assert str(refused.value).startswith(message)


def test_an_id_two_kinds_share_is_refused_naming_both() -> None:
    package = load_package(EXAMPLE).package
    rat = next(e.model for e in package.of("monster") if e.model.id == "mill-rat")
    tobin = next(e.model for e in package.of("npc") if e.model.id == "miller-tobin")
    repository = InMemoryAdventureRepository(
        [rat], npcs=[tobin.model_copy(update={"id": "mill-rat"})]
    )

    with pytest.raises(UnknownContent, match="the id of more than one kind: NPC, monster"):
        repository.resolve("mill-rat")


def test_every_path_a_location_holds_resolves(repository: AdventureRepository) -> None:
    for location in ("old-mill", "crow-creek"):
        for item in nested(repository.location(location)):
            assert repository.resolve(item.path) == item


def test_a_package_has_no_encounter_setup() -> None:
    repository = FileSystemAdventureRepository(EXAMPLE)

    with pytest.raises(UnknownContent, match="Its encounters live in its locations"):
        repository.encounter_setup(ITERATION_001)


# The built-in fight is not a package.


def test_the_built_in_fight_is_unchanged() -> None:
    repository = iteration_001_repository()

    assert repository.encounter_setup(ITERATION_001).opponent_id == "ogre"
    assert repository.monster("ogre").hit_points == 68


def test_the_built_in_fight_has_no_manifest() -> None:
    with pytest.raises(UnknownContent, match="no manifest"):
        iteration_001_repository().manifest()


# A package the engine will not open.


@pytest.fixture
def package(tmp_path: Path) -> Path:
    copy = tmp_path / "the-old-mill"
    shutil.copytree(EXAMPLE, copy)
    return copy


def edit(package: Path, relative: str, change) -> None:
    path = package / relative
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def test_a_package_with_findings_is_refused_naming_the_directory_and_every_finding(
    package: Path,
) -> None:
    edit(package, "npcs/mayor-hollin.json", lambda d: d.update(stat_block="commoner"))
    (package / "assets" / "maps" / "old-mill-map.svg").unlink()

    with pytest.raises(PackageRefused) as refused:
        FileSystemAdventureRepository(package)

    assert str(refused.value).splitlines() == [
        f"The adventure package in {package} was refused: 2 finding(s). "
        "Run validate-adventure on it for the same list.",
        "  npcs/mayor-hollin.json: stat_block: no monster 'commoner' in this package",
        "  assets/maps/old-mill-map.json: file: old-mill-map.svg does not exist beside this entry",
    ]
    assert len(refused.value.findings) == 2


def test_a_package_of_another_schema_version_is_refused(package: Path) -> None:
    edit(package, "adventure.json", lambda d: d.update(schema_version="2.0"))

    with pytest.raises(PackageRefused, match="has major version 2; this loader reads 1.x only"):
        FileSystemAdventureRepository(package)


def test_a_path_that_does_not_exist_is_refused(tmp_path: Path) -> None:
    missing = tmp_path / "adventures" / "the-old-mill"

    with pytest.raises(PackageRefused) as refused:
        FileSystemAdventureRepository(missing)

    assert str(refused.value) == (
        f"The adventure package in {missing} was refused: it is not a directory."
    )


def test_an_empty_directory_is_refused_for_its_missing_manifest(tmp_path: Path) -> None:
    with pytest.raises(PackageRefused, match="adventure.json: missing: every package has a manifest"):
        FileSystemAdventureRepository(tmp_path)


# The engine runs a fight against a monster from the package.


def test_the_encounter_tools_fight_the_packages_mill_rat_on_fixed_dice() -> None:
    state = SessionState(
        party=[
            Character(
                id="brann",
                name="Brann",
                character_class="Fighter",
                level=1,
                armour_class=16,
                max_hit_points=12,
                current_hit_points=12,
            )
        ]
    )
    dice = FixedDice()
    tools = ToolBox(
        state,
        lambda event: None,
        adventure=FileSystemAdventureRepository(EXAMPLE),
        dice=dice,
        journal=Journal("test"),
    )

    def call(tool: str, **arguments):
        return tools.call(tool, arguments)

    # The rat's initiative: 8 + its Dexterity modifier of +2 (score 15).
    dice.then(8)
    started = call("start_encounter", opponents=[{"monster": "mill-rat"}])
    assert started.ok, started.reason
    assert started.data["opponents"][0]["attacks"] == ["Bite"]
    assert started.data["rolls"][0]["modifier"] == 2

    # Brann goes first on 12; the rat's 10 is second.
    call("record_initiative", character_id="brann", total=12, dexterity_modifier=1)
    call("end_turn")

    # Bite: 14 + 4 = 18 hits armour class 16; 1d4 + 2 = 3 + 2 piercing.
    dice.then(14, 3)
    bitten = call("opponent_attack", attack="Bite", target_id="brann")
    assert bitten.ok, bitten.reason
    assert (bitten.data["outcome"], bitten.data["damage_rolled"]) == ("hit", 5)
    assert state.party[0].current_hit_points == 7

    # Brann's sword: 7 damage drops the rat's 7 hit points.
    call("end_turn")
    call("apply_damage", target="opponent", amount=7, damage_type="slashing")
    ended = call("end_encounter", outcome="opponent_defeated")
    assert ended.ok, ended.reason
    assert dice.unused == []
