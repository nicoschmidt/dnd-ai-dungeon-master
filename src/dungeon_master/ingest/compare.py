"""``ingest-compare``: where a transcription and a recognition of the same page disagree.

The list is where the proofreader looks first (ADR-0008, docs/ingest/README.md
step 3). It compares words only: the transcription convention's markup, comments
and punctuation are ignored, and words hyphenated at a line end of the
recognition are joined.

    ingest-compare adventures/<adventure-id>/sources/pages/016.md page.tsv

Exit status: 0 when the two agree, 1 when they differ, 2 when a file cannot be read.
"""

import argparse
import difflib
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .recognise import parse

WORD = re.compile(r"\w+")
COMMENT = re.compile(r"<!--.*?-->", re.S)
FENCE = re.compile(r"^:::[a-z-]*\s*$")
HEADING = re.compile(r"^#+\s+")
LIST_MARKER = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")
EMPHASIS = re.compile(r"\*\*|(?<!\w)_|_(?!\w)")
LINE_END_HYPHEN = re.compile(r"(\w)[-­¬]$")


@dataclass(frozen=True)
class Word:
    text: str
    line: int


def transcription_words(markdown: str) -> list[Word]:
    """The words of a transcription, each with its line in the file."""
    # A comment may not cover a line break in the convention, but if one does,
    # its lines stay, so that every word keeps its line number.
    text = COMMENT.sub(lambda match: "\n" * match.group().count("\n"), markdown)
    words = []
    for number, line in enumerate(text.splitlines(), start=1):
        if FENCE.match(line):
            continue
        line = HEADING.sub("", line)
        line = LIST_MARKER.sub("", line)
        line = EMPHASIS.sub(" ", line)
        words.extend(Word(match.group(), number) for match in WORD.finditer(line))
    return words


def recognition_words(output: str) -> list[str]:
    """The words of a recognition, from ``ingest-recognise`` output or from plain text.

    A word hyphenated at the end of a line is joined with the start of the next
    line when that starts in lower case, as the transcription convention does.
    """
    lines = parse(output)
    texts = [line.text for line in lines] if lines else output.splitlines()
    joined: list[str] = []
    for text in (text.strip() for text in texts):
        if not text:
            continue
        if joined and LINE_END_HYPHEN.search(joined[-1]) and text[:1].islower():
            joined[-1] = joined[-1][:-1] + text
        else:
            joined.append(text)
    return [match.group() for text in joined for match in WORD.finditer(text)]


Kind = Literal["differs", "only in the transcription", "only in the recognition"]


@dataclass(frozen=True)
class Difference:
    kind: Kind
    first_line: int
    """The transcription line the difference starts on, or follows for a run it lacks."""
    last_line: int
    transcription: tuple[str, ...]
    recognition: tuple[str, ...]

    def describe(self) -> str:
        if self.kind == "only in the recognition":
            where = f"after line {self.first_line}" if self.first_line else "before line 1"
        elif self.first_line == self.last_line:
            where = f"line {self.first_line}"
        else:
            where = f"lines {self.first_line}-{self.last_line}"
        if self.kind == "differs":
            what = f'"{" ".join(self.transcription)}" | recognition: "{" ".join(self.recognition)}"'
        elif self.kind == "only in the transcription":
            what = f'"{" ".join(self.transcription)}"'
        else:
            what = f'"{" ".join(self.recognition)}"'
        return f"{where}: {self.kind}: {what}"


def compare(transcription: list[Word], recognition: list[str]) -> list[Difference]:
    """Every run of words where the two readings disagree, in transcription order."""
    matcher = difflib.SequenceMatcher(
        a=[word.text for word in transcription], b=recognition, autojunk=False
    )
    differences = []
    for operation, a1, a2, b1, b2 in matcher.get_opcodes():
        if operation == "equal":
            continue
        ours = transcription[a1:a2]
        theirs = tuple(recognition[b1:b2])
        if operation == "insert":
            line = transcription[a1 - 1].line if a1 else 0
            differences.append(Difference("only in the recognition", line, line, (), theirs))
            continue
        kind: Kind = "differs" if operation == "replace" else "only in the transcription"
        differences.append(
            Difference(
                kind, ours[0].line, ours[-1].line, tuple(word.text for word in ours), theirs
            )
        )
    return differences


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ingest-compare",
        description="List where a transcription and a recognition of the same page disagree.",
    )
    parser.add_argument("transcription", type=Path, help="the page's Markdown transcription")
    parser.add_argument(
        "recognition", type=Path, help="ingest-recognise output, or plain text, of the same page"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        ours = transcription_words(args.transcription.read_text(encoding="utf-8"))
        theirs = recognition_words(args.recognition.read_text(encoding="utf-8"))
    except OSError as error:
        print(error, file=sys.stderr)
        return 2
    differences = compare(ours, theirs)
    for difference in differences:
        print(difference.describe())
    count = len(differences)
    print(f"{count} difference{'' if count == 1 else 's'}")
    return 1 if differences else 0
