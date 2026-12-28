"""``ingest-regions``: draw a location's regions, or a grid, on its map.

The regions are for the maintainer's review: looking at the map shows a wrong
box at once, and fractions do not. The grid is for the structuring session, to
read the fractions off before it writes them. The images are written outside
every repository and never committed.

    ingest-regions PACKAGE old-mill
    ingest-regions PACKAGE old-mill --grid --box 0.3 0.7 0.4 0.3
    ingest-regions MAP.jpg --grid
"""

import argparse
import colorsys
import math
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from ..adventure.models import Area, AssetEntry, Location
from ..adventure.package import AdventurePackage, load_package
from .crop import Box
from .pages import IngestError, refuse_repository, require_pillow

if TYPE_CHECKING:
    from PIL import Image, ImageDraw

type Colour = tuple[int, int, int]

WHOLE = Box(0.0, 0.0, 1.0, 1.0)
LONG_SIDE = 1600
"""A smaller image is enlarged to this many pixels, or the grid could not be read."""
LINE = 4
FONT_SIZE = 22
GRID_FONT_SIZE = 16
LABEL_ROW = 2 * GRID_FONT_SIZE
GRID: Colour = (0, 90, 160)


# Reading the package.


def read_package(root: Path) -> AdventurePackage:
    """The package's files. References are not checked: a unit's regions come before its rest."""
    if not root.is_dir():
        raise IngestError(f"No package at {root}.")
    loaded = load_package(root)
    if loaded.findings:
        found = "\n".join(f"{root.as_posix()}/{finding}" for finding in loaded.findings)
        raise IngestError(f"{found}\nThe package cannot be read. Run validate-adventure first.")
    return loaded.package


def find_location(package: AdventurePackage, id: str) -> Location:
    locations = {entry.model.id: entry.model for entry in package.of("location")}
    if id not in locations:
        raise IngestError(f"No location {id!r}. Locations: {', '.join(locations) or 'none'}.")
    return locations[id]


def map_images(package: AdventurePackage, location: Location) -> dict[str, Path]:
    """The image of each map of the location: those it names, then others its regions are on."""
    entries: dict[str, tuple[str, AssetEntry]] = {
        entry.model.id: (entry.file, entry.model) for entry in package.of("asset")
    }
    on_regions = [region.map for area in location.areas for region in area.region]
    images = {}
    for id in dict.fromkeys([*location.maps, *on_regions]):
        if id not in entries:
            raise IngestError(f"{location.id} names the map {id!r}, which is no asset.")
        file, asset = entries[id]
        images[id] = (package.root / file).with_name(asset.file)
    if not images:
        raise IngestError(f"{location.id} has no map, and no area with a region.")
    return images


# Placing.


@dataclass(frozen=True)
class GridLine:
    """One line of the grid, at a fraction of the whole map."""

    at: float
    place: float
    """Where it is on the part that is drawn, as a fraction of that part."""
    label: str | None


def grid_lines(start: float, size: float) -> list[GridLine]:
    """The lines at every 0.01 of the map from ``start`` on, labelled at every 0.05.

    A part too small for two of those labels has one at every line.
    """
    first, last = math.ceil(start * 100 - 1e-6), math.floor((start + size) * 100 + 1e-6)
    hundredths = range(first, last + 1)
    every = 5 if sum(n % 5 == 0 for n in hundredths) >= 2 else 1
    return [
        GridLine(n / 100, (n / 100 - start) / size, f"{n / 100:.2f}" if n % every == 0 else None)
        for n in hundredths
    ]


def on_part(box: Box, part: Box, width: int, height: int) -> tuple[int, int, int, int] | None:
    """A box of the map in pixels of the drawn part, or None if it lies outside.

    Left, top, right and bottom. A box that reaches out of the part keeps its size.
    """
    if (
        min(box.x + box.w, part.x + part.w) <= max(box.x, part.x)
        or min(box.y + box.h, part.y + part.h) <= max(box.y, part.y)
    ):
        return None
    return (
        round((box.x - part.x) / part.w * width),
        round((box.y - part.y) / part.h * height),
        round((box.x + box.w - part.x) / part.w * width),
        round((box.y + box.h - part.y) / part.h * height),
    )


def area_colour(index: int) -> Colour:
    """A colour of its own for each area of a location, far from its neighbours'."""
    hue = index * 0.618034 % 1  # The golden ratio spreads any number of hues evenly.
    red, green, blue = colorsys.hsv_to_rgb(hue, 1.0, (0.85, 0.6)[index % 2])
    return round(red * 255), round(green * 255), round(blue * 255)


# Drawing.


def open_part(file: Path, part: Box) -> "Image.Image":
    """The part of the image, enlarged if it is small."""
    from PIL import Image

    try:
        with Image.open(file) as image:
            drawn = image.crop(part.pixels(*image.size)).convert("RGB")
    except OSError as error:  # Pillow's UnidentifiedImageError is one.
        raise IngestError(f"{file} cannot be read as an image. An SVG has to be a PNG.") from error
    if min(drawn.size) == 0:
        raise IngestError(f"The box is smaller than a pixel of {file}.")
    larger = LONG_SIDE / max(drawn.size)
    if larger > 1:
        width, height = (max(1, round(side * larger)) for side in drawn.size)
        drawn = drawn.resize((width, height), Image.Resampling.LANCZOS)
    return drawn


def draw_grid(image: "Image.Image", part: Box) -> None:
    """Lines over the image, with labels along all four edges.

    The top and the bottom row are fractions of the width, corners included, so
    a line right at the top or the bottom has no label for its height.
    """
    from PIL import Image, ImageDraw

    width, height = image.size
    lines = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(lines)
    labels: list[tuple[tuple[int, int], str, str]] = []
    for line in grid_lines(part.x, part.w):
        x = min(round(line.place * width), width - 1)
        draw.line([(x, 0), (x, height)], fill=(*GRID, 230 if line.label else 90))
        if line.label:
            labels += [((x, 0), line.label, "mt"), ((x, height - 1), line.label, "mb")]
    for line in grid_lines(part.y, part.h):
        y = min(round(line.place * height), height - 1)
        draw.line([(0, y), (width, y)], fill=(*GRID, 230 if line.label else 90))
        if line.label and LABEL_ROW < y < height - LABEL_ROW:
            labels += [((0, y), line.label, "lm"), ((width - 1, y), line.label, "rm")]
    image.paste(lines, mask=lines)
    draw = ImageDraw.Draw(image)
    for at, label, anchor in labels:
        write(draw, image.size, at, label, anchor, GRID, GRID_FONT_SIZE)


def draw_regions(image: "Image.Image", part: Box, map_id: str, areas: Sequence[Area]) -> None:
    from PIL import ImageDraw

    draw = ImageDraw.Draw(image)
    labels = []
    for index, area in enumerate(areas):
        for region in area.region:
            if region.map != map_id:
                continue
            corners = on_part(Box(region.x, region.y, region.w, region.h), part, *image.size)
            if corners is None:
                continue
            draw.rectangle(corners, outline=area_colour(index), width=LINE)
            labels.append((corners[:2], area.label or area.id, area_colour(index)))
    for at, label, colour in labels:  # Last, so that no other box crosses them.
        write(draw, image.size, at, label, "lt", colour, FONT_SIZE)


def write(
    draw: "ImageDraw.ImageDraw",
    size: tuple[int, int],
    at: tuple[int, int],
    text: str,
    anchor: str,
    colour: Colour,
    font_size: int,
) -> None:
    """White text on a coloured ground, moved into the image where it would reach out of it."""
    left, top, right, bottom = draw.textbbox(at, text, anchor=anchor, font_size=font_size)
    left, top, right, bottom = left - 4, top - 4, right + 4, bottom + 4
    x = max(-left, 0) - max(right - (size[0] - 1), 0)
    y = max(-top, 0) - max(bottom - (size[1] - 1), 0)
    draw.rectangle((left + x, top + y, right + x, bottom + y), fill=colour)
    draw.text((at[0] + x, at[1] + y), text, fill="white", anchor=anchor, font_size=font_size)


# The command.


def draw_map(
    file: Path, out: Path, name: str, areas: Sequence[Area], map_id: str, grid: bool, part: Box
) -> Path:
    image = open_part(file, part)
    if grid:
        draw_grid(image, part)
    draw_regions(image, part, map_id, areas)
    path = out / f"{name}.png"
    image.save(path)
    return path


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ingest-regions",
        description="Draw the regions of a location's areas, or a grid of fractions, on its map.",
    )
    parser.add_argument("source", type=Path, help="a package, or with --grid also a single image")
    parser.add_argument("location", nargs="?", help="the location's id, when source is a package")
    parser.add_argument(
        "--grid",
        action="store_true",
        help="a line at every 0.01 of the map, labelled at every 0.05",
    )
    parser.add_argument(
        "--box",
        type=float,
        nargs=4,
        metavar=("X", "Y", "W", "H"),
        help="only this part of the map, in fractions of it, from the top left",
    )
    parser.add_argument(
        "--out", type=Path, help="folder outside every repository (default: a new temporary one)"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        require_pillow("ingest-regions")
        part = Box(*args.box) if args.box else WHOLE
        areas: Sequence[Area] = ()
        if args.source.is_file():
            if args.location is not None or not args.grid:
                raise IngestError(
                    f"{args.source} is an image: it takes --grid and no location. "
                    "Regions are drawn from a package."
                )
            images, names = {"": args.source}, {"": args.source.stem}
        else:
            if args.location is None:
                raise IngestError(f"Say which location of {args.source}.")
            package = read_package(args.source)
            location = find_location(package, args.location)
            images, areas = map_images(package, location), location.areas
            names = {id: f"{id}-regions" for id in images}
        out = args.out or Path(tempfile.mkdtemp(prefix="ingest-regions-"))
        refuse_repository(out)
        out.mkdir(parents=True, exist_ok=True)
        for id, file in images.items():
            name = names[id] + ("-grid" if args.grid else "")
            print(draw_map(file, out, name, areas, id, args.grid, part))
    except IngestError as error:
        print(error, file=sys.stderr)
        return 2
    without = [f"{area.label or area.id} ({area.name})" for area in areas if not area.region]
    if without:
        # Not among the files, so that `open $(ingest-regions ...)` still works.
        print(f"Without a region: {', '.join(without)}", file=sys.stderr)
    return 0
