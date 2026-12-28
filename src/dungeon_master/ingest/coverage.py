"""``ingest-coverage``: what is missing in the package, and what is on no page.

Compares the transcriptions of a unit's pages with the adventure's package,
sentence by sentence and in both directions, so that the review of a structured
unit can look at those places instead of comparing everything
(docs/ingest/README.md, step 5).

    ingest-coverage adventures/<adventure-id> --pages 3-5

The findings are for a human to judge: an instruction to read a box aloud is
rightly missing in the package. The command writes nothing.

Exit status: 0 nothing to report, 1 findings, 2 something cannot be read.
"""

import argparse
import re
import sys
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel

from ..adventure.models import Prose
from ..adventure.package import AdventurePackage, load_package
from .pages import IngestError
from .transcription import (
    EMPHASIS,
    HEADING,
    LIST_MARKER,
    RUN_IN_HEAD,
    Page,
    Paragraph,
    read_page,
    transcribed_pages,
)

PLAYER_BLOCKS = frozenset({"read-aloud", "handout"})
"""The blocks whose text may reach the table (docs/ingest/transcription.md)."""

BLOCK_NAMES = {
    "read-aloud": "a read-aloud block",
    "handout": "a handout block",
    "sidebar": "a sidebar",
    "stat-block": "a stat block",
}

BOLD_LINE = re.compile(r"^\*\*([^*]+)\*\*$")
TABLE_RULE = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
# A full stop before a lower-case word is an abbreviation or an ordinal. A split
# too many does no harm, because every part is looked for on its own.
SENTENCE_END = re.compile(
    r"""(?: (?<=[!?:]) | (?<=[!?:]["”“»«']) | (?:(?<=[.…])|(?<=[.…]["”“»«']))(?=\s+[^\sa-zäöüß]) )\s+""",
    re.X,
)


# Text, as it is compared: without markup, sentence by sentence.


def _lines(text: str) -> Iterator[tuple[int, str, bool]]:
    """Each line or table cell of a paragraph: its offset, its text, whether it heads a table."""
    lines = text.splitlines()
    for offset, line in enumerate(lines):
        if line.lstrip().startswith("|"):
            if TABLE_RULE.match(line):
                continue
            header = offset + 1 < len(lines) and bool(TABLE_RULE.match(lines[offset + 1]))
            for cell in line.strip().strip("|").split("|"):
                yield offset, cell.strip(), header
        else:
            yield offset, LIST_MARKER.sub("", HEADING.sub("", line)), False


def _plain(text: str) -> str:
    return " ".join(EMPHASIS.sub("", text).split())


def searchable(text: str) -> str:
    """A paragraph as one line without markup, to look for sentences in."""
    return _plain(" ".join(line for _, line, _ in _lines(text)))


def sentences(text: str, *, keep_heads: bool = False) -> Iterator[tuple[int, str]]:
    """The sentences of a paragraph, each with the offset of its line.

    A run-in head such as ``**Rats.**`` becomes a name or an id in the package, so
    it is left out unless ``keep_heads``. So are a table's header row and whatever
    has no letter, such as the numbers a table row stands for.
    """
    for offset, line, header in _lines(text):
        if header:
            continue
        if not keep_heads:
            line = RUN_IN_HEAD.sub("", line)
        for sentence in SENTENCE_END.split(_plain(line)):
            if any(character.isalpha() for character in sentence):
                yield offset, sentence


def contains(text: str, sentence: str) -> bool:
    """Whether the sentence is in the text, not starting or ending inside a word."""
    start = text.find(sentence)
    while start >= 0:
        end = start + len(sentence)
        inside_before = start > 0 and text[start - 1].isalnum() and sentence[0].isalnum()
        inside_after = end < len(text) and text[end].isalnum() and sentence[-1].isalnum()
        if not inside_before and not inside_after:
            return True
        start = text.find(sentence, start + 1)
    return False


# The two sides: passages of the pages, and texts of the package.


@dataclass(frozen=True)
class Passage:
    page: int
    line: int
    block: str | None
    text: str


def passages(pages: Sequence[Page]) -> list[Passage]:
    """Every paragraph of the pages, and each one that runs on to the next page as a whole."""
    found = [
        Passage(p.page, p.line, p.block, searchable(p.text)) for page in pages for p in page.paragraphs
    ]
    for page, following in zip(pages, pages[1:]):
        if not (page.continues and following.continued and following.number == page.number + 1):
            continue
        if page.paragraphs and following.paragraphs:
            last, first = page.paragraphs[-1], following.paragraphs[0]
            if last.block == first.block:
                whole = f"{searchable(last.text)} {searchable(first.text)}"
                found.append(Passage(last.page, last.line, last.block, whole))
    return found


@dataclass(frozen=True)
class PackageText:
    file: str
    field: str
    text: str
    prose: bool
    players: bool
    """Whether the table may get it: the schema's ``x-visibility``."""
    pages: tuple[int, ...] | None
    """The ``source.pages`` of the entity or area it is in; None where it names none."""


def package_texts(package: AdventurePackage) -> list[PackageText]:
    """Every string of the package, with its file and field."""
    entries = [package.manifest] if package.manifest else []
    entries += [entry for kind in package.entities.values() for entry in kind]
    return [text for entry in entries for text in _texts(entry.file, entry.model, "", None)]


def _texts(
    file: str, model: BaseModel, prefix: str, pages: tuple[int, ...] | None
) -> Iterator[PackageText]:
    source = getattr(model, "source", None)
    if source is not None:
        pages = source.pages
    for name, info in type(model).model_fields.items():
        value = getattr(model, name)
        where = f"{prefix}.{name}" if prefix else name
        prose = info.annotation == Prose
        extra = info.json_schema_extra
        players = isinstance(extra, dict) and extra.get("x-visibility") == "players"
        for index, item in enumerate(value if isinstance(value, tuple) else (value,)):
            if isinstance(item, str):
                yield PackageText(file, where, item, prose, players, pages)
            elif isinstance(item, BaseModel):
                key = f"[{getattr(item, 'id', index)}]" if isinstance(value, tuple) else ""
                yield from _texts(file, item, where + key, pages)


# The sections of the pages: one of which nothing is in the package is one line.


@dataclass
class _Section:
    title: str | None
    level: int
    page: int
    line: int
    total: int = 0
    """How many of its sentences were compared."""
    missing: list[tuple[int, int, str]] = field(default_factory=list)
    """Page, line and description of each that is not in the package."""
    children: list["_Section"] = field(default_factory=list)

    def counts(self) -> tuple[int, int]:
        below = [child.counts() for child in self.children]
        return (
            self.total + sum(total for total, _ in below),
            len(self.missing) + sum(missing for _, missing in below),
        )

    def report(self) -> Iterator[tuple[int, int, str]]:
        total, missing = self.counts()
        if self.title is not None and total > 1 and missing == total:
            text = f'section "{self.title}": none of its {total} sentences is in the package'
            yield self.page, self.line, text
            return
        yield from self.missing
        for child in self.children:
            yield from child.report()


@dataclass(frozen=True)
class _Placed:
    """A paragraph to compare, and the section it is in."""

    paragraph: Paragraph
    section: _Section
    creature: str | None = None
    """The title of the stat block it is in."""


def _sectioned(pages: Sequence[Page]) -> tuple[list[_Section], list[_Placed]]:
    """The top sections, and every paragraph to compare.

    A section runs from its heading to the next, across consecutive pages. A stat
    block belongs to the section with its title, such as the creature's
    description, wherever the pages print it; otherwise it is a section of its own.
    """
    tops: list[_Section] = []
    placed: list[_Placed] = []
    stat_blocks: list[tuple[str, Paragraph, _Section, list[Paragraph]]] = []
    by_title: dict[str, _Section] = {}
    path: list[_Section] = []
    previous: int | None = None
    for page in pages:
        if previous is None or page.number != previous + 1:
            path = [_Section(None, 0, page.number, 1)]
            tops.append(path[0])
        previous = page.number
        block_line: int | None = None
        titled = False
        for p in page.paragraphs:
            first_of_block = p.block is not None and p.block_line != block_line
            block_line = p.block_line
            bold = BOLD_LINE.match(p.text) if first_of_block else None
            if p.block == "stat-block":
                if bold:
                    stat_blocks.append((_plain(bold.group(1)), p, path[-1], []))
                    titled = True
                elif first_of_block:
                    # The rest of a stat block the page before began has no title.
                    titled = page.continued and p is page.paragraphs[0] and bool(stat_blocks)
                # Only a trait or an action is compared: the values are not prose.
                if RUN_IN_HEAD.match(p.text):
                    if titled:
                        stat_blocks[-1][3].append(p)
                    else:
                        placed.append(_Placed(p, path[-1]))
            elif p.heading_level and p.block is None:
                while path[-1].level >= p.heading_level:
                    path.pop()
                section = _Section(searchable(p.text), p.heading_level, p.page, p.line)
                path[-1].children.append(section)
                path.append(section)
                by_title.setdefault(section.title.casefold(), section)
            elif p.heading_level or (p.block == "sidebar" and bold):
                continue  # a block's title
            else:
                placed.append(_Placed(p, path[-1]))
    for title, start, around, paragraphs in stat_blocks:
        section = by_title.get(title.casefold())
        if section is None:
            section = _Section(title, around.level + 1, start.page, start.line)
            around.children.append(section)
        placed += [_Placed(p, section, title) for p in paragraphs]
    return tops, placed


# The comparison.


@dataclass(frozen=True)
class Report:
    visibility: tuple[str, ...]
    fixes: tuple[str, ...]
    missing: tuple[str, ...]
    on_no_page: tuple[str, ...]
    without_pages: tuple[str, ...]
    """Files with prose that names no ``source.pages``: a note, not a finding."""

    @property
    def count(self) -> int:
        return len(self.visibility) + len(self.fixes) + len(self.missing) + len(self.on_no_page)


def compare(unit: Sequence[Page], book: Sequence[Page], package: AdventurePackage) -> Report:
    """The unit's pages against the package, and what the package made of them against the book.

    ``book`` is every page transcribed so far, the unit's among them: a sentence of
    the package is on no page only if none of them has it.
    """
    numbers = {page.number for page in unit}
    printed = passages(book)
    texts = package_texts(package)
    visibility = _shown_but_not_for_players(numbers, printed, texts)
    tops, placed = _sectioned(unit)
    visibility += _place_sentences(placed, texts)
    missing = sorted((found for top in tops for found in top.report()), key=lambda found: found[:2])
    return Report(
        visibility=tuple(visibility),
        fixes=tuple(
            f"page {fix.page}, line {fix.line}: <!-- {fix.comment} -->: {fix.reason}"
            for page in unit
            for fix in page.unapplied
        ),
        missing=tuple(f"page {page}, line {line}: {text}" for page, line, text in missing),
        on_no_page=tuple(
            f'{text.file}: {text.field}: "{sentence}"'
            for text in texts
            if text.prose and not text.players and _made_from(text, numbers)
            for _, sentence in sentences(text.text)
            if not any(contains(passage.text, sentence) for passage in printed)
        ),
        without_pages=tuple(
            sorted({text.file for text in texts if text.prose and text.pages is None})
        ),
    )


def _made_from(text: PackageText, numbers: Collection[int]) -> bool:
    return text.pages is not None and not set(text.pages).isdisjoint(numbers)


def _shown_but_not_for_players(
    numbers: Collection[int], printed: Sequence[Passage], texts: Sequence[PackageText]
) -> list[str]:
    """Text the table may get that comes from no read-aloud or handout block.

    An entity made from other pages, or from none it names, is looked at too, but
    only for text these pages print for the dungeon master.
    """
    shown = [passage for passage in printed if passage.block in PLAYER_BLOCKS]
    hidden = [passage for passage in printed if passage.block not in PLAYER_BLOCKS]
    hidden.sort(key=lambda passage: passage.page not in numbers)
    findings = []
    for text in texts:
        if not text.players:
            continue
        for _, sentence in sentences(text.text, keep_heads=True):
            if any(contains(passage.text, sentence) for passage in shown):
                continue
            source = next((p for p in hidden if contains(p.text, sentence)), None)
            if not _made_from(text, numbers) and (source is None or source.page not in numbers):
                continue
            where = f'{text.file}: {text.field}: "{sentence}"'
            if source is None:
                findings.append(f"{where}: players may get it, and it is on no page")
            else:
                kind = BLOCK_NAMES.get(source.block or "", "text for the dungeon master")
                findings.append(
                    f"{where}: players may get it, and page {source.page}, "
                    f"line {source.line} prints it as {kind}"
                )
    return findings


def _place_sentences(placed: Sequence[_Placed], texts: Sequence[PackageText]) -> list[str]:
    """Look for every sentence of the pages in the package, and note the missing in its section.

    Returns the sentences of a read-aloud or handout block that are only in a note.

    Stat blocks share their formulas: "+4 to hit, reach 1.5 m" of one creature is
    in the package with another. So a stat block is looked for in the monster of
    its name only, and where there is none, paragraph by paragraph as a whole.
    """
    everything = [(text, searchable(text.text)) for text in texts]
    monsters: dict[str, set[str]] = {}
    for text in texts:
        if text.file.startswith("monsters/") and text.field == "name":
            monsters.setdefault(text.text.casefold(), set()).add(text.file)
    findings = []
    for item in placed:
        paragraph, section = item.paragraph, item.section
        candidates = everything
        if item.creature is not None:
            files = monsters.get(item.creature.casefold())
            if files:
                candidates = [(text, plain) for text, plain in everything if text.file in files]
            else:
                whole = searchable(paragraph.body)
                candidates = [(text, plain) for text, plain in everything if contains(plain, whole)]
        for_players = paragraph.block in PLAYER_BLOCKS
        for offset, sentence in sentences(paragraph.text, keep_heads=for_players):
            line = paragraph.line + offset
            section.total += 1
            found = [text for text, plain in candidates if contains(plain, sentence)]
            if not found:
                block = f"{BLOCK_NAMES[paragraph.block]}: " if for_players and paragraph.block else ""
                section.missing.append((paragraph.page, line, f'{block}"{sentence}"'))
            elif for_players and not any(text.players for text in found):
                note = next((text for text in found if text.prose), None)
                if note is not None:
                    findings.append(
                        f'page {paragraph.page}, line {line}: "{sentence}": '
                        f"{BLOCK_NAMES[paragraph.block or '']}, but only a note in the package, "
                        f"{note.file}: {note.field}"
                    )
    return findings


# The command.

KINDS = (
    ("visibility", "MOST SERIOUS: visibility differs from the page"),
    ("fixes", "Fixes that do not apply"),
    ("missing", "Missing in the package"),
    ("on_no_page", "On no page"),
)


def format_report(report: Report) -> str:
    out = []
    for name, title in KINDS:
        findings = getattr(report, name)
        if findings:
            out += [f"{title} ({len(findings)})", *(f"  {finding}" for finding in findings), ""]
    if report.without_pages:
        files = ", ".join(report.without_pages)
        out += [f"Not compared with the pages, because it names no source.pages: prose in {files}", ""]
    out.append(
        f"{report.count} finding{'' if report.count == 1 else 's'}: "
        f"{len(report.visibility)} visibility, {len(report.fixes)} fixes, "
        f"{len(report.missing)} missing, {len(report.on_no_page)} on no page"
    )
    return "\n".join(out)


def page_numbers(value: str) -> list[int]:
    """``3-5`` or ``14-18,69`` as page numbers, in order."""
    numbers: set[int] = set()
    for part in value.split(","):
        match = re.fullmatch(r"\s*(\d+)(?:-(\d+))?\s*", part)
        if match is None:
            raise argparse.ArgumentTypeError(f"{value!r} is not pages such as 3-5 or 14-18,69")
        first, last = int(match.group(1)), int(match.group(2) or match.group(1))
        if last < first:
            raise argparse.ArgumentTypeError(f"{part.strip()} runs backwards")
        numbers.update(range(first, last + 1))
    return sorted(numbers)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ingest-coverage",
        description="List what of a unit's pages is missing in the package, and what is on no page.",
    )
    parser.add_argument(
        "adventure", type=Path, help="adventures/<adventure-id>, holding package/ and sources/pages/"
    )
    parser.add_argument(
        "--pages", type=page_numbers, required=True, help="the unit's book pages: 3-5, or 14-18,69"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        unit = [read_page(args.adventure, number) for number in args.pages]
        book = [read_page(args.adventure, number) for number in transcribed_pages(args.adventure)]
    except IngestError as error:
        print(error, file=sys.stderr)
        return 2
    root = args.adventure / "package"
    loaded = load_package(root) if root.is_dir() else None
    if loaded is None:
        print(f"{root}: not a directory", file=sys.stderr)
        return 2
    if loaded.findings:
        for finding in loaded.findings:
            print(f"{root.as_posix()}/{finding}", file=sys.stderr)
        print("The package cannot be read. Run validate-adventure first.", file=sys.stderr)
        return 2
    report = compare(unit, book, loaded.package)
    print(format_report(report))
    return 1 if report.count else 0
