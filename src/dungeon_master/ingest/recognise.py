"""``ingest-recognise``: read a page with local text recognition, in reading order.

The second, independent reading of a page that the transcription is compared
with (ADR-0008). It uses Apple's Vision framework through a small Swift script,
so it runs on macOS only; elsewhere it says so, and the procedure skips the step.

    ingest-recognise SCAN --language de-DE > page.tsv
    ingest-recognise SCANS --page 16 --offset 2 > page.tsv

Prints one line per recognised line: x, y, width, height and the text, tab
separated, positions in fractions of the page from its top left.
"""

import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Protocol

from .pages import IngestError, resolve_scan

COLUMN_SPLIT = 0.5
"""Where the left column ends, as a fraction of the page's width."""

FULL_WIDTH_MARGIN = 0.05
"""How far past the middle a line must reach on both sides to span both columns."""

NOT_HERE = 3
"""Exit status when text recognition is not available on this system."""


@dataclass(frozen=True)
class Line:
    """One recognised line of text, positioned in fractions of the page from its top left."""

    x: float
    y: float
    w: float
    h: float
    text: str

    @property
    def spans_columns(self) -> bool:
        return (
            self.x < COLUMN_SPLIT - FULL_WIDTH_MARGIN
            and self.x + self.w > COLUMN_SPLIT + FULL_WIDTH_MARGIN
        )

    @property
    def in_left_column(self) -> bool:
        return self.x < COLUMN_SPLIT


def parse(output: str) -> list[Line]:
    """Lines from the tab-separated output of the recogniser; anything else is skipped."""
    lines = []
    for row in output.splitlines():
        fields = row.split("\t", 4)
        if len(fields) != 5:
            continue
        try:
            x, y, w, h = (float(value) for value in fields[:4])
        except ValueError:
            continue
        lines.append(Line(x, y, w, h, fields[4]))
    return lines


def reading_order(lines: Iterable[Line]) -> list[Line]:
    """The order a reader takes on a two-column page.

    A line that spans both columns — a chapter heading, a wide box — divides the
    page into bands. Within a band the left column is read down, then the right.
    """
    ordered: list[Line] = []
    band: list[Line] = []

    def close_band() -> None:
        left = [line for line in band if line.in_left_column]
        right = [line for line in band if not line.in_left_column]
        ordered.extend(sorted(left, key=lambda line: line.y))
        ordered.extend(sorted(right, key=lambda line: line.y))
        band.clear()

    for line in sorted(lines, key=lambda line: line.y):
        if line.spans_columns:
            close_band()
            ordered.append(line)
        else:
            band.append(line)
    close_band()
    return ordered


def format_lines(lines: Iterable[Line]) -> str:
    return "".join(
        f"{line.x:.4f}\t{line.y:.4f}\t{line.w:.4f}\t{line.h:.4f}\t{line.text}\n" for line in lines
    )


class Recogniser(Protocol):
    def __call__(self, scan: Path, languages: Sequence[str]) -> str:
        """The recogniser's raw output for one page image."""
        ...


def compiled_recogniser(cache: Path | None = None) -> Path:
    """The Swift script, compiled once and kept in the user's cache.

    Running the script with ``swift`` compiles it on every page, which takes
    half a minute; the compiled program reads a page in seconds. The cached
    program is named after the script's hash, so a changed script is compiled
    again.
    """
    swiftc = shutil.which("swiftc")
    if swiftc is None:
        raise IngestError("ingest-recognise needs Swift: xcode-select --install.")
    source = (resources.files("dungeon_master.ingest") / "recognise.swift").read_bytes()
    cache = cache or Path.home() / "Library" / "Caches" / "dnd-ai-dungeon-master"
    program = cache / f"recognise-{hashlib.sha256(source).hexdigest()[:16]}"
    if program.exists():
        return program
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        script = Path(folder) / "recognise.swift"
        script.write_bytes(source)
        built = Path(folder) / "recognise"
        result = subprocess.run(
            [swiftc, "-O", str(script), "-o", str(built)],
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        if result.returncode != 0:
            raise IngestError(f"Compiling the text recognition failed:\n{result.stderr.strip()}")
        shutil.move(built, program)
    return program


def vision(scan: Path, languages: Sequence[str]) -> str:
    """Read a page with Apple's Vision framework, through the compiled Swift script."""
    program = compiled_recogniser()
    try:
        result = subprocess.run(
            [str(program), str(scan), *languages],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise IngestError(f"Text recognition took over 5 minutes on {scan}.") from error
    if result.returncode != 0:
        raise IngestError(result.stderr.strip() or f"Text recognition failed on {scan}.")
    return result.stdout


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ingest-recognise",
        description="Read a page image with local text recognition (macOS only), in reading order.",
    )
    parser.add_argument("source", type=Path, help="a page image, or a folder of scans")
    parser.add_argument("--page", type=int, help="the book page, when source is a folder")
    parser.add_argument(
        "--offset", type=int, default=0, help="scan number minus book page (default 0)"
    )
    parser.add_argument(
        "--language",
        action="append",
        default=[],
        help="a recognition language such as de-DE; repeat for more (default: detected)",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    recogniser: Recogniser = vision,
    platform: str = sys.platform,
) -> int:
    args = _parser().parse_args(argv)
    if platform != "darwin":
        print(
            "ingest-recognise uses Apple's Vision framework and runs on macOS only. "
            "Skip the cross-check on this system and say so in the pull request.",
            file=sys.stderr,
        )
        return NOT_HERE
    try:
        scan = resolve_scan(args.source, args.page, args.offset)
        lines = reading_order(parse(recogniser(scan, args.language)))
    except IngestError as error:
        print(error, file=sys.stderr)
        return 2
    sys.stdout.write(format_lines(lines))
    return 0
