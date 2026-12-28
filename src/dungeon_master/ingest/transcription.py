"""Reading a page's transcription (docs/ingest/transcription.md).

The structuring session copies prose with this instead of typing it, and
``ingest-coverage`` compares with it, so both see the same text: comments
removed, and the maintainer's decided fixes applied.

    from pathlib import Path
    from dungeon_master.ingest.transcription import read_page

    page = read_page(Path("adventures/the-old-mill"), 4)
    page.paragraph("Rats everywhere.").text
    page.paragraph("**Rats.**").body  # without its run-in head

A fix is a comment right after the printed text, ``grains<!-- fix: grains ->
grain -->``. One whose printed text does not stand there is not applied; it is
in the page's ``unapplied``.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from .pages import IngestError

COMMENT = re.compile(r"<!--(.*?)-->", re.S)
FENCE = re.compile(r"^:::([a-z-]*)\s*$")
HEADING = re.compile(r"^(#+)\s+")
LIST_MARKER = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")
EMPHASIS = re.compile(r"\*\*|(?<!\w)_|_(?!\w)")
RUN_IN_HEAD = re.compile(r"^\*\*_?[^*]*?[.:]_?\*\*\s+")
"""A bold head that starts a paragraph and ends in a full stop or a colon:
``**Rats.**`` or ``**_Rats:_**``. ``**Armour Class** 12`` is not one."""

_FIX = re.compile(r"^\s*fix\b", re.S)
_FIX_PARTS = re.compile(r"^\s*fix:\s*(\S.*?)\s*->\s*(.*?)\s*$", re.S)


@dataclass(frozen=True)
class Paragraph:
    """One paragraph, list, table or heading of a page, as Markdown."""

    page: int
    line: int
    """The line of the file it starts on."""
    text: str
    block: str | None = None
    """The kind of the fenced block it is in: read-aloud, sidebar, stat-block, handout."""
    block_line: int | None = None
    """The line that block starts on, which tells two blocks of a kind apart."""

    @property
    def body(self) -> str:
        """The text without its run-in head, for a head that became a name or an id."""
        return RUN_IN_HEAD.sub("", self.text)

    @property
    def heading_level(self) -> int:
        """The number of ``#``, or 0 for a paragraph that is no heading."""
        match = HEADING.match(self.text)
        return len(match.group(1)) if match else 0


@dataclass(frozen=True)
class UnappliedFix:
    page: int
    line: int
    comment: str
    reason: str


@dataclass(frozen=True)
class Page:
    number: int
    paragraphs: tuple[Paragraph, ...]
    unapplied: tuple[UnappliedFix, ...] = ()
    continued: bool = False
    """Its first paragraph continues the page before."""
    continues: bool = False
    """Its last paragraph runs on to the next page."""

    def paragraph(self, starts: str) -> Paragraph:
        """The one paragraph that starts with ``starts``; fails if there is none or several."""
        found = [p for p in self.paragraphs if p.text.startswith(starts)]
        if len(found) != 1:
            raise IngestError(f"Page {self.number}: {len(found)} paragraphs start with {starts!r}.")
        return found[0]


def pages_folder(adventure: Path) -> Path:
    return adventure / "sources" / "pages"


def transcribed_pages(adventure: Path) -> list[int]:
    """The numbers of the pages that have a transcription."""
    return sorted(int(p.stem) for p in pages_folder(adventure).glob("*.md") if p.stem.isdecimal())


def read_page(adventure: Path, number: int) -> Page:
    """The transcription of a book page of ``adventures/<adventure-id>``."""
    path = pages_folder(adventure) / f"{number:03d}.md"
    try:
        markdown = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise IngestError(f"Page {number} cannot be read: {path}: {error}") from error
    return parse_page(number, markdown)


def parse_page(number: int, markdown: str) -> Page:
    text, unapplied = _resolve_comments(number, markdown)
    comments = {match.group(1).strip() for match in COMMENT.finditer(markdown)}
    return Page(
        number=number,
        paragraphs=tuple(_paragraphs(number, text)),
        unapplied=tuple(unapplied),
        continued="continued" in comments,
        continues="continues" in comments,
    )


def _resolve_comments(number: int, markdown: str) -> tuple[str, list[UnappliedFix]]:
    """The page without comments and with its fixes applied. Every line keeps its number."""
    text = ""
    unapplied = []
    end = 0
    for match in COMMENT.finditer(markdown):
        text += markdown[end : match.start()]
        end = match.end()
        comment = match.group(1)
        if _FIX.match(comment):
            line = markdown.count("\n", 0, match.start()) + 1
            parts = _FIX_PARTS.match(comment)
            if parts is None:
                reason = "not of the form `fix: printed -> corrected`"
                unapplied.append(UnappliedFix(number, line, comment.strip(), reason))
            elif not text.endswith(parts.group(1)):
                reason = f'"{parts.group(1)}" does not stand right before it'
                unapplied.append(UnappliedFix(number, line, comment.strip(), reason))
            else:
                text = text[: -len(parts.group(1))] + parts.group(2)
        text += "\n" * comment.count("\n")
    return text + markdown[end:], unapplied


def _paragraphs(number: int, text: str) -> list[Paragraph]:
    paragraphs: list[Paragraph] = []
    lines: list[str] = []
    start = 0
    block: str | None = None
    block_line: int | None = None

    def close() -> None:
        if lines:
            joined = "\n".join(lines)
            paragraphs.append(Paragraph(number, start, joined, block, block_line))
            lines.clear()

    for line_number, line in enumerate(text.splitlines(), start=1):
        fence = FENCE.match(line)
        heading = HEADING.match(line)
        if fence or heading or not line.strip():
            close()
        if fence:
            block = fence.group(1) or None
            block_line = line_number if block else None
        elif line.strip():
            if not lines:
                start = line_number
            lines.append(line.rstrip())
            if heading:
                close()
    close()
    return paragraphs
