"""``ingest-crop``: cut a page image into its two columns, or into a box.

A crop is for reading a hard passage closely: text near the binding, small
print, a dark box. It is written outside every repository and never committed.

    ingest-crop SCAN --columns
    ingest-crop SCANS --page 16 --offset 2 --box 0.05 0.40 0.45 0.20 --out DIR
"""

import argparse
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .pages import IngestError, page_name, refuse_repository, resolve_scan

COLUMN_OVERLAP = 0.02
"""How far each column reaches past the middle, so a word in the gutter is in one whole."""


@dataclass(frozen=True)
class Box:
    """A part of a page, in fractions of its width and height, from the top left."""

    x: float
    y: float
    w: float
    h: float

    def __post_init__(self) -> None:
        if self.x < 0 or self.y < 0 or self.w <= 0 or self.h <= 0:
            raise IngestError(f"A box starts at 0 or more and has a size: {self}.")
        if self.x + self.w > 1 + 1e-9 or self.y + self.h > 1 + 1e-9:
            raise IngestError(f"A box ends inside the page, at 1 or less: {self}.")

    def pixels(self, width: int, height: int) -> tuple[int, int, int, int]:
        """Left, top, right and bottom in pixels of an image of this size."""
        return (
            round(self.x * width),
            round(self.y * height),
            round((self.x + self.w) * width),
            round((self.y + self.h) * height),
        )


def columns(overlap: float = COLUMN_OVERLAP) -> tuple[Box, Box]:
    """The left and the right half of a page, each reaching ``overlap`` past the middle."""
    return Box(0.0, 0.0, 0.5 + overlap, 1.0), Box(0.5 - overlap, 0.0, 0.5 + overlap, 1.0)


def crop(scan: Path, boxes: dict[str, Box], out: Path, name: str) -> list[Path]:
    """Write one PNG per box into ``out``, named ``<name>-<key>.png``."""
    try:
        from PIL import Image  # Only this command needs it: the ``ingest`` extra.
    except ImportError as error:
        raise IngestError(
            "ingest-crop needs Pillow: pip install -e '.[ingest]' in the engine's checkout."
        ) from error

    refuse_repository(out)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    with Image.open(scan) as image:
        for key, box in boxes.items():
            path = out / f"{name}-{key}.png"
            image.crop(box.pixels(*image.size)).save(path)
            written.append(path)
    return written


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ingest-crop",
        description="Cut a page image into its two columns, or into a box.",
    )
    parser.add_argument("source", type=Path, help="a page image, or a folder of scans")
    parser.add_argument("--page", type=int, help="the book page, when source is a folder")
    parser.add_argument(
        "--offset", type=int, default=0, help="scan number minus book page (default 0)"
    )
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--columns", action="store_true", help="the left and the right column")
    what.add_argument(
        "--box",
        type=float,
        nargs=4,
        metavar=("X", "Y", "W", "H"),
        help="a box in fractions of the page, from the top left",
    )
    parser.add_argument(
        "--out", type=Path, help="folder outside every repository (default: a new temporary one)"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        scan = resolve_scan(args.source, args.page, args.offset)
        if args.columns:
            left, right = columns()
            boxes = {"left": left, "right": right}
        else:
            boxes = {"box": Box(*args.box)}
        out = args.out or Path(tempfile.mkdtemp(prefix="ingest-crop-"))
        for path in crop(scan, boxes, out, page_name(args.page, scan)):
            print(path)
    except IngestError as error:
        print(error, file=sys.stderr)
        return 2
    return 0
