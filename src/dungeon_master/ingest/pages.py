"""Finding a page's scan, and keeping tool output out of repositories."""

import re
from pathlib import Path

IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic"})


class IngestError(Exception):
    """A tool cannot do what it was asked; the message says why, for the maintainer."""


def require_pillow(command: str) -> None:
    """Only the commands that write images need Pillow: the ``ingest`` extra."""
    try:
        import PIL  # noqa: F401
    except ImportError as error:
        raise IngestError(
            f"{command} needs Pillow: pip install -e '.[ingest]' in the engine's checkout."
        ) from error


def scan_number(path: Path) -> int | None:
    """The last number in a scan's file name: ``Scan-18.jpg`` is 18."""
    numbers = re.findall(r"\d+", path.stem)
    return int(numbers[-1]) if numbers else None


def resolve_scan(source: Path, page: int | None, offset: int) -> Path:
    """The scan of a book page.

    ``source`` is either an image, used as it is, or a folder of scans. In a folder,
    the scan of book page ``page`` is the one numbered ``page + offset``: the scanner
    numbers files, the book numbers pages, and the two differ by a fixed offset.
    """
    if source.is_file():
        return source
    if not source.is_dir():
        raise IngestError(f"No image or folder at {source}.")
    if page is None:
        raise IngestError(f"{source} is a folder: say which book page with --page.")
    wanted = page + offset
    found = sorted(
        path
        for path in source.iterdir()
        if path.suffix.lower() in IMAGE_SUFFIXES and scan_number(path) == wanted
    )
    if len(found) == 1:
        return found[0]
    if not found:
        raise IngestError(
            f"No scan numbered {wanted} in {source} (book page {page}, offset {offset})."
        )
    names = ", ".join(path.name for path in found)
    raise IngestError(f"More than one scan numbered {wanted} in {source}: {names}.")


def page_name(page: int | None, scan: Path) -> str:
    """How a tool names its output: by the book page if known, else by the scan."""
    return f"page-{page:03d}" if page is not None else scan.stem


def enclosing_repository(path: Path) -> Path | None:
    """The git work tree that contains ``path``, if any."""
    for folder in (path.resolve(), *path.resolve().parents):
        if (folder / ".git").exists():
            return folder
    return None


def refuse_repository(path: Path) -> None:
    """Refuse to write into a repository: crops and recognition output are never committed."""
    repository = enclosing_repository(path)
    if repository is not None:
        raise IngestError(
            f"{path} is inside the repository {repository}. Tool output is not "
            "committed (ADR-0008): write it to a folder outside every repository, "
            "or leave --out away for a temporary one."
        )
