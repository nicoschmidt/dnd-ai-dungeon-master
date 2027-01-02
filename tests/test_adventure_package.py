"""The v1 adventure package: its schema, its loader and `validate-adventure` (#4).

The example package in `tests/fixtures/the-old-mill/` is original content
(see its PROVENANCE.md). Each check is shown failing on a copy of it with one
thing broken, so a test names exactly the mistake it guards against.
"""

import json
import shutil
import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from dungeon_master.adventure import schema
from dungeon_master.adventure.models import Area, Encounter, Opponent, PerCharacter, Region
from dungeon_master.adventure.package import load_package, validate_package
from dungeon_master.adventure.validate import main

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "tests" / "fixtures" / "the-old-mill"


@pytest.fixture
def package(tmp_path: Path) -> Path:
    copy = tmp_path / "the-old-mill"
    shutil.copytree(EXAMPLE, copy)
    return copy


def edit(package: Path, relative: str, change: Callable[[dict], object]) -> None:
    path = package / relative
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def findings(package: Path) -> list[str]:
    return [str(f) for f in validate_package(package)]


# The example package.


def test_the_example_package_is_valid(capsys) -> None:
    assert main([str(EXAMPLE)]) == 0
    assert "a valid adventure package (schema 1.6)" in capsys.readouterr().out


def test_the_example_package_holds_every_kind_of_entity() -> None:
    loaded = load_package(EXAMPLE)

    assert loaded.findings == []
    assert loaded.package.manifest is not None
    counts = {kind: len(entries) for kind, entries in loaded.package.entities.items()}
    assert counts == {
        "location": 2,
        "quest": 2,
        "npc": 2,
        "monster": 4,
        "item": 1,
        "table": 1,
        "rule": 1,
        "handout": 1,
        "asset": 3,
    }


def test_the_example_package_validates_against_the_committed_json_schema() -> None:
    """What the content repository would see, reading the schema files without the engine."""
    where = {
        "adventure": ["adventure.json"],
        "location": ["locations/*.json"],
        "quest": ["quests/*.json"],
        "npc": ["npcs/*.json"],
        "monster": ["monsters/*.json"],
        "item": ["items/*.json"],
        "table": ["tables/*.json"],
        "rule": ["rules/*.json"],
        "handout": ["handouts/*.json"],
        "asset": ["assets/*/*.json"],
    }
    checked = 0
    for name, patterns in where.items():
        committed = json.loads((schema.DEFAULT_OUTPUT / schema.file_name(name)).read_text())
        validator = Draft202012Validator(committed)
        for pattern in patterns:
            for file in sorted(EXAMPLE.glob(pattern)):
                errors = [e.message for e in validator.iter_errors(json.loads(file.read_text()))]
                assert errors == [], f"{file.relative_to(EXAMPLE)}: {errors}"
                checked += 1
    assert checked == 18


# The schema files are generated from the models.


def test_the_committed_schemas_are_current() -> None:
    committed = sorted(p.name for p in schema.DEFAULT_OUTPUT.glob("*"))

    assert committed == sorted(schema.file_name(n) for n in schema.SCHEMAS)
    for name in schema.SCHEMAS:
        path = schema.DEFAULT_OUTPUT / schema.file_name(name)
        assert path.read_text(encoding="utf-8") == schema.render(name), (
            f"{path.name} is stale. Run `python -m dungeon_master.adventure.schema` and commit "
            "the result."
        )


def test_the_generator_writes_what_the_test_compares(tmp_path: Path) -> None:
    (tmp_path / "scene.schema.json").write_text("{}")

    schema.main(["schema", str(tmp_path)])

    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        schema.file_name(n) for n in schema.SCHEMAS
    )
    assert (tmp_path / "npc.schema.json").read_text() == schema.render("npc")


def _marked_for_players(node: object, path: str = "") -> set[str]:
    found: set[str] = set()
    if isinstance(node, dict):
        if node.get("x-visibility") == "players":
            found.add(path)
        for key, value in node.items():
            found |= _marked_for_players(value, f"{path}/{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            found |= _marked_for_players(value, f"{path}/{i}")
    return found


def test_only_read_aloud_and_handout_text_may_reach_the_table() -> None:
    marked = {
        (name, path)
        for name in schema.SCHEMAS
        for path in _marked_for_players(schema.entity_schema(name))
    }

    # ReadAloud covers read_aloud, on_discovery and the manifest's introduction.
    assert {path for _, path in marked} == {"/$defs/ReadAloud/properties/text", "/properties/text"}
    assert {name for name, path in marked if path == "/properties/text"} == {"handout"}


# The schema version.


@pytest.mark.parametrize(
    ("version", "message"),
    [
        ("2.0", "schema_version 2.0 has major version 2; this loader reads 1.x only"),
        ("0.9", "schema_version 0.9 has major version 0; this loader reads 1.x only"),
        ("1.7", "schema_version 1.7 is newer than this loader's 1.6; update the engine"),
        ("one", "schema_version is missing or not MAJOR.MINOR"),
    ],
)
def test_a_version_the_loader_does_not_read_is_refused_before_anything_else(
    package: Path, version: str, message: str
) -> None:
    edit(package, "adventure.json", lambda d: d.update(schema_version=version))
    edit(package, "npcs/mayor-hollin.json", lambda d: d.update(stat_block="nobody"))

    result = findings(package)

    assert len(result) == 1
    assert result[0].startswith(f"adventure.json: {message}")


def test_a_package_without_a_manifest_is_refused(package: Path) -> None:
    (package / "adventure.json").unlink()

    assert findings(package) == ["adventure.json: missing: every package has a manifest"]


# Layer 1: each file against its model.


@pytest.mark.parametrize(
    ("relative", "change", "expected"),
    [
        (
            "locations/old-mill.json",
            lambda d: d["areas"][2]["secrets"][0]["check"].update(dc=0),
            "locations/old-mill.json: areas[2].secrets[0].check.dc: Input should be greater than or equal to 1",
        ),
        (
            "locations/old-mill.json",
            lambda d: d.update(kind="castle"),
            "locations/old-mill.json: kind: Input should be 'settlement', 'site', 'wilderness' or 'dungeon'",
        ),
        (
            "assets/maps/old-mill-map.json",
            lambda d: d.update(visibility="everyone"),
            "assets/maps/old-mill-map.json: visibility: Input should be 'players' or 'gm'",
        ),
        (
            "handouts/notice-old-mill.json",
            lambda d: d.update(text="One string, not paragraphs."),
            "handouts/notice-old-mill.json: text: Input should be a valid tuple",
        ),
        (
            "monsters/mill-rat.json",
            lambda d: d.update(challenge_rating="1/8"),
            "monsters/mill-rat.json: challenge_rating: Extra inputs are not permitted",
        ),
        (
            "tables/crow-creek-rumours.json",
            lambda d: d.update(dice="d6"),
            "tables/crow-creek-rumours.json: dice: String should match pattern",
        ),
    ],
    ids=["dc of 0", "unknown kind", "unknown visibility", "prose not a list", "unknown field", "dice"],
)
def test_a_file_that_breaks_its_schema_is_named_with_the_field(
    package: Path, relative: str, change, expected: str
) -> None:
    edit(package, relative, change)

    assert any(f.startswith(expected) for f in findings(package)), findings(package)


def test_a_file_that_is_not_json_is_named(package: Path) -> None:
    (package / "items" / "lantern-of-truth.json").write_text('{"id": "lantern-of-truth",\n')

    assert findings(package) == [
        "items/lantern-of-truth.json: not JSON: Expecting property name enclosed in double "
        "quotes, line 2 column 1",
        # The treasure that names it no longer resolves.
        "locations/old-mill.json: areas[4].treasure[0].items[0]: no item 'lantern-of-truth' "
        "in this package",
    ]


def test_what_is_not_part_of_a_package_is_named(package: Path) -> None:
    (package / "scenes").mkdir()
    (package / "monsters" / "notes.txt").write_text("rats")
    (package / "assets" / "sounds").mkdir()
    (package / ".git").mkdir()

    assert findings(package) == [
        "assets/sounds: not an asset directory; expected maps, portraits, art",
        "monsters/notes.txt: not a .json file",
        "scenes: not part of a package; expected adventure.json, locations, quests, npcs, "
        "monsters, items, tables, rules, handouts, assets",
    ]


# Layer 2: the package checks.


@pytest.mark.parametrize(
    ("relative", "change", "expected"),
    [
        (
            "npcs/mayor-hollin.json",
            lambda d: d.update(stat_block="commoner"),
            "npcs/mayor-hollin.json: stat_block: no monster 'commoner' in this package",
        ),
        (
            "npcs/mayor-hollin.json",
            lambda d: d.update(home="crow-creek/bakery"),
            "npcs/mayor-hollin.json: home: no area 'crow-creek/bakery' in this package",
        ),
        (
            "adventure.json",
            lambda d: d.update(start="old-town"),
            "adventure.json: start: no location 'old-town' in this package",
        ),
        (
            "adventure.json",
            lambda d: d.update(cover="old-mill-map"),
            "adventure.json: cover: asset 'old-mill-map' is a map, not a cover",
        ),
        (
            "locations/old-mill.json",
            lambda d: d["areas"][0]["connections"][0].update(to="a9"),
            "locations/old-mill.json: areas[0].connections[0].to: no area 'a9' in old-mill",
        ),
        (
            "locations/old-mill.json",
            lambda d: d["areas"][0]["connections"][0].update(to="crow-creek/town-hall"),
            "locations/old-mill.json: areas[0].connections[0].to: 'crow-creek/town-hall' is in "
            "another location; use exits",
        ),
        (
            "locations/old-mill.json",
            lambda d: d["areas"][2]["connections"][1].update(secret="hatch"),
            "locations/old-mill.json: areas[2].connections[1].secret: no secret 'hatch'",
        ),
        (
            "locations/old-mill.json",
            lambda d: d["areas"][2]["encounters"][0]["scaling"][0]["opponents"][0].update(
                monster="giant-rat"
            ),
            "locations/old-mill.json: areas[2].encounters[0].scaling[0].opponents[0].monster: "
            "no monster 'giant-rat' in this package",
        ),
        (
            "locations/old-mill.json",
            lambda d: d["areas"][4]["read_aloud"][0].update(id="ledger"),
            "locations/old-mill.json: old-mill/a5/ledger is both a read-aloud block and a secret",
        ),
        (
            "locations/old-mill.json",
            lambda d: d["leaving_encounters"][0]["opponents"][0].update(monster="mob"),
            "locations/old-mill.json: leaving_encounters[0].opponents[0].monster: "
            "no monster 'mob' in this package",
        ),
        (
            "locations/old-mill.json",
            lambda d: d["leaving_encounters"][0].update(id="a1"),
            "locations/old-mill.json: old-mill/a1 is both an area and an encounter",
        ),
        (
            "quests/silence-the-mill.json",
            lambda d: d.update(giver={"area": "crow-creek"}),
            "quests/silence-the-mill.json: giver.area: 'crow-creek' is not <location>/<area>",
        ),
        (
            "quests/the-millers-debt.json",
            lambda d: d.update(availability={"after": ["save-the-bakery"]}),
            "quests/the-millers-debt.json: availability.after[0]: no quest 'save-the-bakery' in "
            "this package",
        ),
        (
            "tables/crow-creek-rumours.json",
            lambda d: d["rows"][3].update(ref="old-mill/a9"),
            "tables/crow-creek-rumours.json: rows[3].ref: 'old-mill/a9' names nothing in this "
            "package",
        ),
        (
            "rules/rumours-at-the-kettle.json",
            lambda d: d.update(tables=["tavern-brawls"]),
            "rules/rumours-at-the-kettle.json: tables[0]: no table 'tavern-brawls' in this package",
        ),
        (
            "assets/maps/old-mill-map.json",
            lambda d: d.update(shows="old-barn"),
            "assets/maps/old-mill-map.json: shows: 'old-barn' names nothing in this package",
        ),
    ],
    ids=[
        "stat block",
        "home area",
        "start",
        "asset of the wrong kind",
        "connection",
        "connection to another location",
        "secret of a connection",
        "scaled opponent",
        "nested id twice",
        "leaving opponent",
        "leaving encounter id twice",
        "giver area",
        "quest availability",
        "table row",
        "rule table",
        "asset shows",
    ],
)
def test_every_reference_resolves(package: Path, relative: str, change, expected: str) -> None:
    edit(package, relative, change)

    assert findings(package) == [expected]


def test_a_location_cannot_take_a_path_of_the_introduction(package: Path) -> None:
    location = {
        "id": "introduction",
        "name": "The Introduction, an inn",
        "kind": "site",
        "areas": [{"id": "intro", "name": "Taproom"}],
    }
    (package / "locations" / "introduction.json").write_text(json.dumps(location))

    assert findings(package) == [
        "locations/introduction.json: introduction/intro is both a read-aloud block and an area"
    ]


def test_a_file_name_must_equal_its_id(package: Path) -> None:
    edit(package, "monsters/mill-rat.json", lambda d: d.update(id="rat"))

    result = findings(package)

    assert result[0] == "monsters/mill-rat.json: id 'rat' differs from the file name"
    # What names the rat by its file name no longer finds it.
    assert any("no monster 'mill-rat'" in f for f in result[1:])


def test_a_secret_may_be_named_by_its_path(package: Path) -> None:
    edit(
        package,
        "locations/old-mill.json",
        lambda d: d["areas"][2]["connections"][1].update(secret="old-mill/a3/trapdoor"),
    )

    assert findings(package) == []


def test_an_asset_entry_needs_its_image(package: Path) -> None:
    (package / "assets" / "maps" / "old-mill-map.svg").unlink()

    assert findings(package) == [
        "assets/maps/old-mill-map.json: file: old-mill-map.svg does not exist beside this entry"
    ]


def test_an_image_needs_its_asset_entry(package: Path) -> None:
    (package / "assets" / "art" / "map-legend.png").write_bytes(b"\x89PNG")

    assert findings(package) == ["assets/art/map-legend.png: an image without an asset entry beside it"]


def test_an_asset_lives_in_the_directory_of_its_kind(package: Path) -> None:
    edit(package, "assets/art/cover.json", lambda d: d.update(kind="map"))

    assert findings(package) == [
        "adventure.json: cover: asset 'cover' is a map, not a cover",
        "assets/art/cover.json: kind: a map does not belong in assets/art/",
    ]


@pytest.mark.parametrize(
    ("dice", "rows", "expected"),
    [
        ("1d6", [[1, 2], [3, 6]], []),
        ("1d6", [[1, 2], [4, 6]], ["no row for 3 of 1d6"]),
        ("1d6", [[1, 3], [3, 6]], ["more than one row for 3 of 1d6"]),
        ("1d6", [[1, 1], [2, 2]], ["no row for 3–6 of 1d6"]),
        ("1d6", [[1, 6], [7, 7]], ["rows[1].range: 7–7 lies outside 1d6 (1–6)"]),
        ("1d6", [[6, 1]], ["rows[0].range: 6 is above 1", "no row for 1–6 of 1d6"]),
        ("2d6", [[2, 6], [7, 7], [8, 12]], []),
        ("2d6", [[1, 12]], ["rows[0].range: 1–12 lies outside 2d6 (2–12)"]),
        ("1d4+1", [[2, 5]], []),
    ],
)
def test_a_tables_rows_cover_every_result_of_its_die_exactly_once(
    package: Path, dice: str, rows: list, expected: list[str]
) -> None:
    def rewrite(table: dict) -> None:
        table["dice"] = dice
        table["rows"] = [{"range": r, "text": ["A rumour."]} for r in rows]

    edit(package, "tables/crow-creek-rumours.json", rewrite)

    assert findings(package) == [f"tables/crow-creek-rumours.json: {e}" for e in expected]


def test_quest_availability_may_not_go_round_in_a_circle(package: Path) -> None:
    edit(
        package,
        "quests/silence-the-mill.json",
        lambda d: d.update(availability={"after": ["the-millers-debt"]}),
    )

    assert findings(package) == [
        "quests/silence-the-mill.json: availability never comes: "
        "silence-the-mill → the-millers-debt → silence-the-mill"
    ]


def test_a_quest_that_waits_for_itself_is_a_circle_too(package: Path) -> None:
    edit(
        package,
        "quests/the-millers-debt.json",
        lambda d: d.update(availability={"after": ["the-millers-debt"]}),
    )

    assert findings(package) == [
        "quests/the-millers-debt.json: availability never comes: the-millers-debt → the-millers-debt"
    ]


# The command.


def test_the_command_names_every_finding_and_fails(package: Path, capsys) -> None:
    edit(package, "npcs/mayor-hollin.json", lambda d: d.update(stat_block="commoner"))
    edit(package, "monsters/villager.json", lambda d: d.update(size="enormous"))

    assert main([str(package)]) == 1

    out, err = capsys.readouterr()
    lines = out.splitlines()
    assert len(lines) == 4
    assert lines[0].startswith(f"{package.as_posix()}/monsters/villager.json: size:")
    # Everything naming the monster that no longer loads, and the NPC naming a missing one.
    assert lines[1] == (
        f"{package.as_posix()}/locations/old-mill.json: leaving_encounters[0].opponents[0]"
        ".monster: no monster 'villager' in this package"
    )
    assert lines[2] == (
        f"{package.as_posix()}/npcs/mayor-hollin.json: stat_block: no monster 'commoner' in "
        "this package"
    )
    assert lines[3] == (
        f"{package.as_posix()}/npcs/miller-tobin.json: stat_block: no monster 'villager' in "
        "this package"
    )
    assert "4 finding(s)" in err


def test_the_command_refuses_a_directory_that_does_not_exist(tmp_path: Path, capsys) -> None:
    assert main([str(tmp_path / "nowhere")]) == 2
    assert "not a directory" in capsys.readouterr().err


def test_the_command_is_installed_as_validate_adventure() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())

    assert project["project"]["scripts"]["validate-adventure"] == (
        "dungeon_master.adventure.validate:main"
    )


# Opponent counts (schema 1.1, #95).


def opponent(count: object) -> Opponent:
    return Opponent.model_validate({"monster": "mill-rat", "count": count})


@pytest.mark.parametrize(
    ("count", "party_size", "expected"),
    [
        (2, 4, 2),
        ("1d4+1", 4, "1d4+1"),
        ({"per_character": 1}, 4, 4),
        ({"per_character": 2}, 3, 6),
        ({"per_character": 1, "plus": 1}, 4, 5),
        ({"per_character": 1, "plus": 1, "max": 5}, 3, 4),
        ({"per_character": 1, "plus": 1, "max": 5}, 6, 5),
        ({}, 1, 1),
    ],
)
def test_the_number_of_opponents_for_a_party(count: object, party_size: int, expected: object) -> None:
    assert opponent(count).count_for(party_size) == expected


def test_a_party_has_at_least_one_character() -> None:
    with pytest.raises(ValueError, match="at least one character"):
        opponent(2).count_for(0)


@pytest.mark.parametrize(
    "count",
    [{"per_character": 0}, {"plus": -1}, {"max": 0}, {"each": 1}, 0, "2d"],
)
def test_a_count_that_means_nothing_is_refused(count: object) -> None:
    with pytest.raises(ValidationError):
        opponent(count)


def encounter_with_scaling() -> Encounter:
    return Encounter.model_validate(
        {
            "id": "rats",
            "opponents": [{"monster": "mill-rat", "count": {"per_character": 1, "max": 5}}],
            "scaling": [
                {"party_size": {"max": 2}, "opponents": [{"monster": "mill-rat", "count": 1}]},
                {"party_size": {"min": 7}, "opponents": [{"monster": "villager"}]},
            ],
        }
    )


@pytest.mark.parametrize(
    ("party_size", "expected"),
    [(1, [("mill-rat", 1)]), (2, [("mill-rat", 1)]), (3, [("mill-rat", 3)]), (6, [("mill-rat", 5)]), (7, [("villager", 1)])],
)
def test_scaling_picks_the_opponents_and_their_counts_count_the_same_party(
    party_size: int, expected: list[tuple[str, int]]
) -> None:
    encounter = encounter_with_scaling()
    opponents = encounter.opponents_for(party_size)
    assert [(o.monster, o.count_for(party_size)) for o in opponents] == expected


def test_the_example_package_has_a_count_per_character(package: Path) -> None:
    location = load_package(package).package.of("location")
    counts = [
        o.count
        for entry in location
        if entry.model.travel
        for encounter in entry.model.travel.encounters
        for o in encounter.opponents
    ]
    assert PerCharacter(per_character=1, plus=1, max=5) in counts


def declare(package: Path, version: str) -> None:
    """Declare a minor before 1.4, and take out what 1.4 and 1.5 added in several files."""
    edit(package, "adventure.json", lambda d: d.update(schema_version=version))
    edit(package, "monsters/rat-keeper.json", one_type_of_damage)
    edit(package, "locations/crow-creek.json", lambda d: d.pop("tables"))
    edit(package, "tables/crow-creek-rumours.json", lambda d: d.pop("each_row_once"))
    edit(package, "locations/old-mill.json", undisguise)


def one_type_of_damage(data: dict) -> None:
    for action in data["actions"]:
        action["attack"].pop("further_damage", None)


def undisguise(data: dict) -> None:
    for area in data["areas"]:
        for encounter in area.get("encounters", []):
            for opponent in encounter["opponents"]:
                opponent.pop("seen_as", None)


def without_additions_since(version: str) -> Callable[[dict], None]:
    """Take out of old-mill.json what the minors after ``version`` added."""

    def change(data: dict) -> None:
        if version < "1.1":
            data["travel"]["encounters"][0]["opponents"][0]["count"] = 2
        if version < "1.2":
            for area in data["areas"]:
                area["region"] = area["region"][0]
            del data["leaving_encounters"]
        if version < "1.3":
            for area in data["areas"]:
                for connection in area["connections"]:
                    connection.pop("direction", None)

    return change


def test_a_1_0_package_loads_and_validates_unchanged(package: Path) -> None:
    declare(package, "1.0")
    edit(package, "locations/old-mill.json", without_additions_since("1.0"))

    assert findings(package) == []


def test_a_count_per_character_in_a_1_0_package_is_a_finding(package: Path) -> None:
    declare(package, "1.0")
    edit(package, "locations/old-mill.json", without_additions_since("1.1"))

    assert findings(package) == [
        "locations/old-mill.json: travel.encounters[0].opponents[0].count: "
        "a count per character needs schema_version 1.1"
    ]


def test_a_dice_count_that_can_roll_no_opponent_is_a_finding(package: Path) -> None:
    edit(
        package,
        "locations/old-mill.json",
        lambda d: d["areas"][2]["encounters"][0]["opponents"][0].update(count="1d4-1"),
    )

    assert findings(package) == [
        "locations/old-mill.json: areas[2].encounters[0].opponents[0].count: "
        "1d4-1 can roll no opponent at all"
    ]


# An area in several regions (schema 1.2, #96).


def box(x: float, map: str = "old-mill-map") -> dict:
    return {"map": map, "x": x, "y": 0.1, "w": 0.2, "h": 0.2}


def area(**fields: object) -> Area:
    return Area.model_validate({"id": "a1", "name": "Yard", **fields})


@pytest.mark.parametrize(
    ("region", "expected"),
    [
        ([box(0.1), box(0.5, "valley-overview")], [box(0.1), box(0.5, "valley-overview")]),
        ([box(0.1)], [box(0.1)]),
        ([], []),
        (box(0.1), [box(0.1)]),
        (None, []),
    ],
    ids=["several", "one", "none", "1.1 object", "1.1 null"],
)
def test_an_areas_region_is_always_a_list(region: object, expected: list[dict]) -> None:
    assert area(region=region).region == tuple(Region(**b) for b in expected)


def test_an_area_without_a_region_has_none() -> None:
    assert area().region == ()


@pytest.mark.parametrize("region", [[{"map": "old-mill-map"}], {"map": "old-mill-map"}, "a1"])
def test_a_region_that_means_nothing_is_refused(region: object) -> None:
    with pytest.raises(ValidationError):
        area(region=region)


def test_the_example_package_has_an_area_in_two_regions(package: Path) -> None:
    (location,) = [
        entry.model for entry in load_package(package).package.of("location")
        if entry.model.id == "old-mill"
    ]
    mill_room = next(area for area in location.areas if area.id == "a2")
    assert len(mill_room.region) == 2


def test_every_region_of_an_area_must_lie_on_a_map(package: Path) -> None:
    def second_box_elsewhere(data: dict) -> None:
        data["areas"][1]["region"][1]["map"] = "cover"
        data["areas"][1]["region"].append(box(0.1, "old-barn-map"))

    edit(package, "locations/old-mill.json", second_box_elsewhere)

    assert findings(package) == [
        "locations/old-mill.json: areas[1].region[1].map: asset 'cover' is a cover, not a map",
        "locations/old-mill.json: areas[1].region[2].map: no asset 'old-barn-map' in this package",
    ]


def test_a_1_1_package_loads_and_validates_unchanged(package: Path) -> None:
    declare(package, "1.1")
    edit(package, "locations/old-mill.json", without_additions_since("1.1"))

    assert findings(package) == []


def test_several_regions_in_a_1_1_package_are_a_finding(package: Path) -> None:
    declare(package, "1.1")
    edit(package, "locations/old-mill.json", without_additions_since("1.2"))
    edit(package, "locations/old-mill.json", lambda d: d.pop("leaving_encounters"))

    assert findings(package) == [
        "locations/old-mill.json: areas[1].region: several regions need schema_version 1.2"
    ]


# Encounters when the party leaves (schema 1.2, #97).


def test_the_example_package_has_an_encounter_when_leaving(package: Path) -> None:
    (location,) = [
        entry.model for entry in load_package(package).package.of("location")
        if entry.model.id == "old-mill"
    ]
    assert [e.id for e in location.leaving_encounters] == ["angry-villagers"]
    assert location.leaving == (
        "If the party leaves Tobin in the cellar, he is gone by the next morning.",
    )


def test_an_encounter_when_leaving_in_a_1_1_package_is_a_finding(package: Path) -> None:
    def one_region_each(data: dict) -> None:
        for area in data["areas"]:
            area["region"] = area["region"][:1]

    declare(package, "1.1")
    edit(package, "locations/old-mill.json", without_additions_since("1.2"))
    edit(package, "locations/old-mill.json", one_region_each)

    assert findings(package) == [
        "locations/old-mill.json: leaving_encounters: encounters when leaving need "
        "schema_version 1.2"
    ]


# Where a connection leaves its area (schema 1.3, #116).


def test_a_1_2_package_loads_and_validates_unchanged(package: Path) -> None:
    declare(package, "1.2")
    edit(package, "locations/old-mill.json", without_additions_since("1.2"))

    assert findings(package) == []


def test_a_connections_direction_in_a_1_2_package_is_a_finding(package: Path) -> None:
    declare(package, "1.2")

    assert findings(package)[0] == (
        "locations/old-mill.json: areas[0].connections[0].direction: "
        "a connection's direction needs schema_version 1.3"
    )


# The tables of a location, and rows that come up once (schema 1.4, #177).


def test_a_1_3_package_loads_and_validates_unchanged(package: Path) -> None:
    declare(package, "1.3")

    assert findings(package) == []


NEST = "locations/old-mill.json: areas[3].encounters[0].opponents[1]"


@pytest.mark.parametrize(
    ("seen_as", "why"),
    [
        ("owlbear", "no monster 'owlbear' in this package"),
        ("rat-keeper", "a disguise is another monster"),
    ],
)
def test_a_disguise_is_another_monster_of_the_package(
    package: Path, seen_as: str, why: str
) -> None:
    def change(data: dict) -> None:
        data["areas"][3]["encounters"][0]["opponents"][1]["seen_as"] = seen_as

    edit(package, "locations/old-mill.json", change)

    assert findings(package) == [f"{NEST}.seen_as: {why}"]


def test_the_additions_of_1_4_in_a_1_3_package_are_findings(package: Path) -> None:
    edit(package, "adventure.json", lambda d: d.update(schema_version="1.3"))
    edit(package, "monsters/rat-keeper.json", one_type_of_damage)

    assert findings(package) == [
        "locations/crow-creek.json: tables: a location's tables need schema_version 1.4",
        f"{NEST}.seen_as: an opponent in disguise needs schema_version 1.4",
        "tables/crow-creek-rumours.json: each_row_once: rows that come up once need "
        "schema_version 1.4",
    ]


def test_a_location_names_only_tables_that_exist(package: Path) -> None:
    edit(package, "locations/crow-creek.json", lambda d: d.update(tables=["weather"]))

    (finding,) = findings(package)
    assert finding.startswith("locations/crow-creek.json: tables[0]: ")
    assert "'weather'" in finding


# Damage of a second type (schema 1.5, #110).


def test_a_1_4_package_loads_and_validates_unchanged(package: Path) -> None:
    edit(package, "adventure.json", lambda d: d.update(schema_version="1.4"))
    edit(package, "monsters/rat-keeper.json", one_type_of_damage)

    assert findings(package) == []


def test_damage_of_a_second_type_in_a_1_4_package_is_a_finding(package: Path) -> None:
    edit(package, "adventure.json", lambda d: d.update(schema_version="1.4"))

    assert findings(package) == [
        "monsters/rat-keeper.json: actions[1].attack.further_damage: "
        "damage of a second type needs schema_version 1.5"
    ]


@pytest.mark.parametrize("missing", ["damage_dice", "damage_die", "damage_type"])
def test_a_further_part_needs_its_dice_and_its_type(package: Path, missing: str) -> None:
    def change(data: dict) -> None:
        del data["actions"][1]["attack"]["further_damage"][0][missing]

    edit(package, "monsters/rat-keeper.json", change)

    assert any(
        f.startswith(f"monsters/rat-keeper.json: actions[1].attack.further_damage[0].{missing}")
        for f in findings(package)
    )


# A quest after some of several others (schema 1.6, #189).


def after(at_least: int, *others: str) -> Callable[[dict], None]:
    return lambda d: d.update(availability={"after": list(others), "at_least": at_least})


def test_a_quest_may_come_after_some_of_several_others(package: Path) -> None:
    third = {"id": "the-bakers-dozen", "name": "A Dozen", "availability": {"initial": True}}
    (package / "quests" / "the-bakers-dozen.json").write_text(json.dumps(third))
    edit(package, "adventure.json", lambda d: d.update(schema_version="1.6"))
    edit(
        package,
        "quests/the-millers-debt.json",
        after(1, "silence-the-mill", "the-bakers-dozen"),
    )

    assert findings(package) == []


def test_a_1_5_package_loads_and_validates_unchanged(package: Path) -> None:
    edit(package, "adventure.json", lambda d: d.update(schema_version="1.5"))

    assert findings(package) == []


def test_some_of_several_quests_in_a_1_5_package_is_a_finding(package: Path) -> None:
    edit(package, "adventure.json", lambda d: d.update(schema_version="1.5"))
    edit(package, "quests/the-millers-debt.json", after(1, "silence-the-mill"))

    assert findings(package) == [
        "quests/the-millers-debt.json: availability.at_least: "
        "some of several quests need schema_version 1.6"
    ]


@pytest.mark.parametrize(
    ("at_least", "others"),
    [
        (0, ["silence-the-mill"]),
        (-1, ["silence-the-mill"]),
        (2, ["silence-the-mill"]),
        (2, ["silence-the-mill", "silence-the-mill"]),
    ],
    ids=["none", "negative", "more than there are", "one named twice"],
)
def test_at_least_has_to_fit_the_list(package: Path, at_least: int, others: list[str]) -> None:
    edit(package, "adventure.json", lambda d: d.update(schema_version="1.6"))
    edit(package, "quests/the-millers-debt.json", after(at_least, *others))

    assert findings(package) == [
        f"quests/the-millers-debt.json: availability.at_least: {at_least} is not between 1 and "
        "the number of quests in after, 1"
    ]


def test_at_least_does_not_get_around_a_circle(package: Path) -> None:
    edit(package, "adventure.json", lambda d: d.update(schema_version="1.6"))
    edit(
        package,
        "quests/the-millers-debt.json",
        after(1, "silence-the-mill", "the-millers-debt"),
    )

    assert findings(package) == [
        "quests/the-millers-debt.json: availability never comes: the-millers-debt → the-millers-debt"
    ]
