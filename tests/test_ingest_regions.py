"""``ingest-regions`` (#159): a location's regions and a grid, drawn on its map.

On the example package, with a generated white image in the place of its SVG map.
"""

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from PIL import Image

from dungeon_master.ingest import regions
from dungeon_master.ingest.crop import Box
from dungeon_master.ingest.regions import area_colour, grid_lines, on_part

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "the-old-mill"
WHITE = (255, 255, 255)
A1, A2, A3 = (area_colour(index) for index in range(3))


def change(file: Path, edit: Callable[[dict], object]) -> None:
    raw = json.loads(file.read_text(encoding="utf-8"))
    edit(raw)
    file.write_text(json.dumps(raw), encoding="utf-8")


def add_map(package: Path, id: str, size: tuple[int, int]) -> None:
    maps = package / "assets" / "maps"
    Image.new("RGB", size, "white").save(maps / f"{id}.png")
    entry = {"id": id, "file": f"{id}.png", "kind": "map", "visibility": "gm"}
    (maps / f"{id}.json").write_text(json.dumps(entry), encoding="utf-8")


@pytest.fixture
def package(tmp_path: Path) -> Path:
    root = tmp_path / "package"
    shutil.copytree(EXAMPLE, root)
    (root / "assets/maps/old-mill-map.svg").unlink()
    add_map(root, "old-mill-map", (2000, 1000))
    return root


@pytest.fixture
def mill(package: Path) -> Path:
    return package / "locations" / "old-mill.json"


@pytest.fixture
def labels(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, tuple[int, int]]]:
    """Every label that is drawn, and where, in the order drawn."""
    written: list[tuple[str, tuple[int, int]]] = []
    write = regions.write

    def noted(draw, size, at, text, *rest) -> None:
        written.append((text, at))
        write(draw, size, at, text, *rest)

    monkeypatch.setattr(regions, "write", noted)
    return written


def colours(image: Image.Image) -> set[tuple[int, int, int]]:
    return {colour for _, colour in image.getcolors(maxcolors=1 << 24)}


# Regions.


def test_a_box_is_drawn_where_its_fractions_say(
    package: Path, tmp_path: Path, labels: list, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"

    assert regions.main([str(package), "old-mill", "--out", str(out)]) == 0

    written = out / "old-mill-map-regions.png"
    printed = capsys.readouterr()
    assert (printed.out, printed.err) == (f"{written}\n", "")
    with Image.open(written) as image:
        assert image.size == (2000, 1000)
        # A3: x 0.10 to 0.28, y 0.55 to 0.75. On its edge, inside it and outside.
        assert image.getpixel((400, 550)) == A3
        assert image.getpixel((560, 650)) == A3
        assert image.getpixel((400, 750)) == A3
        assert image.getpixel((400, 650)) == WHITE
        assert image.getpixel((400, 780)) == WHITE
    assert ("A3", (200, 550)) in labels


def test_an_area_in_two_places_has_the_same_colour_in_both(
    package: Path, tmp_path: Path, labels: list
) -> None:
    regions.main([str(package), "old-mill", "--out", str(tmp_path / "out")])

    with Image.open(tmp_path / "out" / "old-mill-map-regions.png") as image:
        assert image.getpixel((1500, 50)) == A2
        assert image.getpixel((1700, 750)) == A2
    assert [at for text, at in labels if text == "A2"] == [(1000, 50), (1500, 550)]


def test_every_area_of_a_large_location_has_its_own_colour() -> None:
    assert len({area_colour(index) for index in range(40)}) == 40


def test_each_map_gets_an_image_with_its_own_regions(
    package: Path, mill: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    add_map(package, "old-mill-cellar", (1600, 1600))
    cellar = {"map": "old-mill-cellar", "x": 0.25, "y": 0.25, "w": 0.5, "h": 0.5}
    change(mill, lambda raw: raw["areas"][0].update(region=[cellar]))

    regions.main([str(package), "old-mill", "--out", str(tmp_path / "out")])

    files = [Path(line) for line in capsys.readouterr().out.splitlines()]
    assert [file.name for file in files] == [
        "old-mill-map-regions.png",
        "old-mill-cellar-regions.png",
    ]
    ground, below = (Image.open(file) for file in files)
    assert A1 not in colours(ground) and A3 in colours(ground)
    assert A1 in colours(below) and A3 not in colours(below)
    assert below.getpixel((800, 400)) == A1


def test_an_area_without_a_region_is_named_and_one_without_a_label_is_drawn_by_its_id(
    package: Path, mill: Path, tmp_path: Path, labels: list, capsys: pytest.CaptureFixture[str]
) -> None:
    def forget(raw: dict) -> None:
        del raw["areas"][2]["region"]
        del raw["areas"][3]["label"]

    name = json.loads(mill.read_text(encoding="utf-8"))["areas"][2]["name"]
    change(mill, forget)

    assert regions.main([str(package), "old-mill", "--out", str(tmp_path / "out")]) == 0

    assert capsys.readouterr().err == f"Without a region: A3 ({name})\n"
    assert {text for text, _ in labels} == {"A1", "A2", "a4", "A5"}


def test_a_map_is_drawn_before_any_area_has_a_region(
    package: Path, mill: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    change(mill, lambda raw: [area.pop("region") for area in raw["areas"]])

    assert regions.main([str(package), "old-mill", "--out", str(tmp_path / "out")]) == 0

    printed = capsys.readouterr()
    assert printed.out.endswith("old-mill-map-regions.png\n")
    assert printed.err.count("(") == 5


def test_a_box_of_the_map_in_pixels_of_the_part() -> None:
    part = Box(0.5, 0.5, 0.5, 0.25)

    assert on_part(Box(0.6, 0.55, 0.1, 0.1), part, 1000, 500) == (200, 100, 400, 300)
    assert on_part(Box(0.4, 0.55, 0.2, 0.1), part, 1000, 500) == (-200, 100, 200, 300)
    assert on_part(Box(0.1, 0.1, 0.4, 0.4), part, 1000, 500) is None


# The grid.


def test_the_grid_has_a_line_at_every_hundredth_and_a_label_at_every_fifth() -> None:
    lines = grid_lines(0.0, 1.0)

    assert [line.at for line in lines] == [n / 100 for n in range(101)]
    assert [line.label for line in lines if line.label][:3] == ["0.00", "0.05", "0.10"]
    assert sum(line.label is not None for line in lines) == 21


def test_the_labels_on_a_part_are_fractions_of_the_whole_map(
    package: Path, tmp_path: Path, labels: list
) -> None:
    image = package / "assets/maps/old-mill-map.png"
    out = tmp_path / "out"

    box = ["--box", "0.3", "0.62", "0.2", "0.2"]
    assert regions.main([str(image), "--grid", *box, "--out", str(out)]) == 0

    with Image.open(out / "old-mill-map-grid.png") as part:
        assert part.size == (1600, 800)  # 400 × 200 of the map, enlarged.
    assert [(text, at) for text, at in labels if at[1] == 0] == [
        ("0.30", (0, 0)),
        ("0.35", (400, 0)),
        ("0.40", (800, 0)),
        ("0.45", (1200, 0)),
        ("0.50", (1599, 0)),
    ]
    beside = [(text, at) for text, at in labels if at[0] == 0 and at[1] not in (0, 799)]
    assert beside == [
        ("0.65", (0, 120)),
        ("0.70", (0, 320)),
        ("0.75", (0, 520)),
        ("0.80", (0, 720)),
    ]


def test_in_the_corners_stand_the_labels_of_the_width(
    package: Path, tmp_path: Path, labels: list
) -> None:
    image = package / "assets/maps/old-mill-map.png"

    box = ["--box", "0.3", "0.5", "0.2", "0.2"]
    regions.main([str(image), "--grid", *box, "--out", str(tmp_path / "out")])

    assert [text for text, at in labels if at in ((0, 0), (1599, 0), (0, 799), (1599, 799))] == [
        *("0.30", "0.30", "0.50", "0.50")
    ]


def test_a_part_too_small_for_two_labels_is_labelled_at_every_line() -> None:
    assert [line.label for line in grid_lines(0.41, 0.03)] == ["0.41", "0.42", "0.43", "0.44"]
    assert [round(line.place, 6) for line in grid_lines(0.405, 0.02)] == [0.25, 0.75]


def test_the_grid_lies_over_a_package_map_with_its_regions(package: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"

    assert regions.main([str(package), "old-mill", "--grid", "--out", str(out)]) == 0

    with Image.open(out / "old-mill-map-regions-grid.png") as image:
        assert image.getpixel((400, 550)) == A3
        assert image.getpixel((410, 652)) == WHITE
        assert image.getpixel((420, 652)) != WHITE  # The line at 0.21.


# Refusals, and where it writes.


def test_nothing_is_written_into_a_repository(
    package: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repository = tmp_path / "repo"
    (repository / ".git").mkdir(parents=True)

    assert regions.main([str(package), "old-mill", "--out", str(repository / "out")]) == 2

    assert "inside the repository" in capsys.readouterr().err
    assert [entry.name for entry in repository.iterdir()] == [".git"]


def test_without_out_it_writes_to_a_new_temporary_folder(
    package: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    (tmp_path / "tmp").mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path / "tmp"))

    regions.main([str(package), "old-mill"])

    written = Path(capsys.readouterr().out.strip())
    assert written.is_file()
    assert written.parent.parent == tmp_path / "tmp"


@pytest.mark.parametrize(
    ("arguments", "reason"),
    [
        (["{package}"], "Say which location"),
        (["{package}", "mill"], "No location 'mill'. Locations: crow-creek, old-mill."),
        (["{package}", "crow-creek"], "crow-creek has no map, and no area with a region."),
        (["{package}/nowhere", "old-mill"], "No package at"),
        (["{package}/assets/maps/old-mill-map.png"], "it takes --grid and no location"),
        (["{package}/adventure.json", "--grid"], "cannot be read as an image"),
        (["{package}", "old-mill", "--box", "0.9", "0", "0.2", "1"], "A box ends inside"),
    ],
)
def test_what_it_cannot_draw_it_refuses_with_the_reason(
    arguments: list[str], reason: str, package: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    filled = [argument.format(package=package) for argument in arguments]

    assert regions.main(filled) == 2

    assert reason in capsys.readouterr().err


def test_an_svg_a_missing_asset_and_a_broken_file_are_refused(
    package: Path, mill: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert regions.main([str(EXAMPLE), "old-mill"]) == 2
    assert "An SVG has to be a PNG" in capsys.readouterr().err

    change(mill, lambda raw: raw.update(maps=["loft-map"]))
    assert regions.main([str(package), "old-mill"]) == 2
    assert "old-mill names the map 'loft-map', which is no asset." in capsys.readouterr().err

    mill.write_text("{", encoding="utf-8")
    assert regions.main([str(package), "old-mill"]) == 2
    assert "Run validate-adventure first." in capsys.readouterr().err
