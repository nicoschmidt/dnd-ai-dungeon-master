"""The ingest example (docs/ingest/example/) agrees with the example package it describes.

The example shows one transcribed page and what it becomes. If the fixture or the
page changes without the other, the example teaches something false — this test
catches that. It reads the page by the transcription convention's markup.
"""

import re
from pathlib import Path

import pytest

from dungeon_master.adventure.models import Location

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "docs/ingest/example/adventures/the-old-mill/sources/pages/004.md"
LOCATION = ROOT / "tests/fixtures/the-old-mill/locations/old-mill.json"

BLOCK = re.compile(r"^:::(?P<kind>[a-z-]+)\n(?P<body>.*?)\n:::$", re.M | re.S)
AREA_HEADING = re.compile(r"^### (?P<label>[A-Z][0-9]+)\. (?P<name>.+)$", re.M)


def paragraphs(text: str) -> tuple[str, ...]:
    return tuple(p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip())


def blocks(kind: str) -> list[tuple[str, ...]]:
    page = PAGE.read_text(encoding="utf-8")
    return [paragraphs(m["body"]) for m in BLOCK.finditer(page) if m["kind"] == kind]


@pytest.fixture(scope="module")
def location() -> Location:
    return Location.model_validate_json(LOCATION.read_text(encoding="utf-8"))


def read_aloud_texts(location: Location) -> list[tuple[str, ...]]:
    texts = [block.text for block in location.arrival.read_aloud] if location.arrival else []
    for area in location.areas:
        texts += [block.text for block in area.read_aloud]
        for secret in area.secrets:
            texts += [block.text for block in secret.on_discovery]
    return texts


def gm_notes(location: Location) -> list[str]:
    notes = list(location.overview)
    for area in location.areas:
        notes += area.gm_notes
        for encounter in area.encounters:
            notes += encounter.gm_notes
        for secret in area.secrets:
            notes += secret.gm_notes
    return notes


def test_the_page_has_read_aloud_blocks_and_a_sidebar() -> None:
    assert len(blocks("read-aloud")) == 3
    assert len(blocks("sidebar")) == 1


def test_every_read_aloud_block_is_a_read_aloud_text_of_the_location(location: Location) -> None:
    texts = read_aloud_texts(location)
    for block in blocks("read-aloud"):
        assert block in texts, f"not a read-aloud text of {location.id}: {block}"


def test_a_sidebar_is_for_the_dungeon_master_only(location: Location) -> None:
    texts = {paragraph for text in read_aloud_texts(location) for paragraph in text}
    notes = gm_notes(location)
    for block in blocks("sidebar"):
        body = [p for p in block if not (p.startswith("**") and p.endswith("**"))]
        assert body, "a sidebar with only a title"
        for paragraph in body:
            assert paragraph in notes, f"sidebar text is in no gm_notes: {paragraph}"
            assert paragraph not in texts, f"sidebar text reaches the table: {paragraph}"


def test_every_area_heading_names_an_area_by_its_label_and_name(location: Location) -> None:
    page = PAGE.read_text(encoding="utf-8")
    headings = [(m["label"], m["name"]) for m in AREA_HEADING.finditer(page)]
    assert headings == [("A2", "Mill room"), ("A3", "Grain store")]
    areas = {area.label: area.name for area in location.areas}
    for label, name in headings:
        assert areas.get(label) == name, f"no area {label} named {name!r}"


def test_the_page_has_no_unresolved_reading() -> None:
    assert "<!-- unsure" not in PAGE.read_text(encoding="utf-8")
