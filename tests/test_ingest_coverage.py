"""Reading a transcription, and comparing it with the package in both directions (#113).

Every page and package here is the example adventure or written for this test.
"""

import json
import re
import shutil
from pathlib import Path

import pytest

from dungeon_master.ingest import coverage
from dungeon_master.ingest.compare import transcription_words
from dungeon_master.ingest.pages import IngestError
from dungeon_master.ingest.transcription import parse_page, read_page

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "docs/ingest/example/adventures/the-old-mill"
FIXTURE = ROOT / "tests/fixtures/the-old-mill"

# Reading a transcription.


def test_a_page_is_read_as_paragraphs_with_their_lines_and_blocks() -> None:
    page = read_page(EXAMPLE, 4)
    grain = page.paragraph("Sacks of grain")
    assert (grain.page, grain.line, grain.block) == (4, 14, "read-aloud")
    assert page.paragraph("Rats everywhere.").block is None
    assert page.paragraph("They flee").block == "sidebar"
    assert page.paragraph("### A3.").heading_level == 3
    assert not any("<!--" in p.text or ":::" in p.text for p in page.paragraphs)


def test_a_paragraph_is_copied_with_or_without_its_run_in_head() -> None:
    treasure = read_page(EXAMPLE, 4).paragraph("**Treasure.**")
    assert treasure.text == "**Treasure.** A pouch with 12 sp, dropped by a customer long ago."
    assert treasure.body == "A pouch with 12 sp, dropped by a customer long ago."
    assert parse_page(1, "**_Rats:_** They bite.").paragraphs[0].body == "They bite."
    assert parse_page(1, "**Armour Class** 12").paragraphs[0].body == "**Armour Class** 12"


def test_a_start_that_names_no_paragraph_or_several_is_refused() -> None:
    page = parse_page(4, "The rats bite.\n\nThe rats flee.\n")
    with pytest.raises(IngestError, match="Page 4: 2 paragraphs start with 'The rats'"):
        page.paragraph("The rats")
    with pytest.raises(IngestError, match="0 paragraphs"):
        page.paragraph("The cats")


def test_text_right_after_a_block_or_a_heading_is_a_paragraph_of_its_own() -> None:
    page = parse_page(4, "## Mill\nOld.\n:::read-aloud\nDust.\n:::\nNew.\n- one\n- two\n")
    assert [(p.line, p.text, p.block) for p in page.paragraphs] == [
        (1, "## Mill", None),
        (2, "Old.", None),
        (4, "Dust.", "read-aloud"),
        (6, "New.\n- one\n- two", None),
    ]


def test_a_fix_corrects_the_text_right_before_it() -> None:
    page = parse_page(4, "Sacks of grains<!-- fix: grains -> grain -->, gnawed open.\n")
    assert page.paragraphs[0].text == "Sacks of grain, gnawed open."
    assert page.unapplied == ()


def test_a_fix_may_follow_the_note_it_answers() -> None:
    page = parse_page(4, 'Sacks of grains<!-- note: "grain"? --><!-- fix: grains -> grain -->.')
    assert page.paragraphs[0].text == "Sacks of grain."


@pytest.mark.parametrize(
    ("comment", "reason"),
    [
        ("fix: sack -> bag", '"sack" does not stand right before it'),
        ("fix: grains", "not of the form"),
        ("fix grains -> grain", "not of the form"),
    ],
)
def test_a_fix_that_does_not_apply_leaves_the_text_and_is_kept(comment: str, reason: str) -> None:
    page = parse_page(4, f"Dust.\n\nSacks of grains<!-- {comment} -->.\n")
    assert page.paragraphs[1].text == "Sacks of grains."
    [fix] = page.unapplied
    assert (fix.line, fix.comment) == (3, comment)
    assert reason in fix.reason


def test_the_cross_check_with_the_scan_still_sees_the_printed_text() -> None:
    words = transcription_words("Sacks of grains<!-- fix: grains -> grain -->.")
    assert [word.text for word in words] == ["Sacks", "of", "grains"]


# The comparison, on small pages.


class Adventure:
    """An adventure folder with a few pages, and one location made from page 4."""

    def __init__(self, root: Path) -> None:
        self.root = root
        (root / "sources/pages").mkdir(parents=True)
        self.write("adventure.json", {
            "schema_version": "1.3", "id": "mill", "title": "Mill", "language": "en",
            "levels": {"min": 1, "max": 2}, "start": "mill",
        })  # fmt: skip

    def write(self, file: str, content: dict) -> None:
        path = self.root / "package" / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(content), encoding="utf-8")

    def page(self, number: int, markdown: str) -> None:
        (self.root / f"sources/pages/{number:03d}.md").write_text(markdown, encoding="utf-8")

    def area(self, pages: tuple[int, ...] = (4,), **fields: object) -> None:
        area = {"id": "a3", "name": "Grain store", "source": {"pages": pages}, **fields}
        self.write("locations/mill.json", {"id": "mill", "name": "Mill", "kind": "site", "areas": [area]})

    def monster(self, name: str, bite: str, **fields: object) -> None:
        monster_id = name.lower().replace(" ", "-")
        self.write(f"monsters/{monster_id}.json", {
            "id": monster_id, "name": name, "source": {"pages": [4]}, "size": "small",
            "type": "beast", "alignment": "unaligned", "armour_class": 12, "hit_points": 7,
            "speed_m": {"walk": 9}, "senses": {"passive_perception": 10},
            "ability_scores": dict.fromkeys(
                ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"), 10
            ),
            "challenge": {"rating": "1/8", "xp": 25},
            "actions": [{"name": "Bite", "text": [bite]}], **fields,
        })  # fmt: skip

    def report(self, *numbers: int) -> coverage.Report:
        unit = [read_page(self.root, number) for number in numbers or (4,)]
        book = [read_page(self.root, n) for n in coverage.transcribed_pages(self.root)]
        loaded = coverage.load_package(self.root / "package")
        assert loaded.findings == []
        return coverage.compare(unit, book, loaded.package)


@pytest.fixture
def adventure(tmp_path: Path) -> Adventure:
    return Adventure(tmp_path / "mill")


def test_a_page_that_is_all_in_the_package_has_no_finding(adventure: Adventure) -> None:
    adventure.page(4, "### Grain store\n\n:::read-aloud\nSacks of _grain_.\n:::\n\n**Rats.** They bite.\n")
    adventure.area(read_aloud=[{"id": "enter", "text": ["Sacks of grain."]}], gm_notes=["They bite."])
    assert adventure.report().count == 0


def test_a_dropped_sentence_is_missing(adventure: Adventure) -> None:
    adventure.page(4, "### Grain store\n\nRats everywhere. The door sticks. It creaks.\n")
    adventure.area(gm_notes=["Rats everywhere. It creaks."])
    report = adventure.report()
    assert report.missing == ('page 4, line 3: "The door sticks."',)
    assert report.on_no_page == ()


def test_a_changed_sentence_is_found_from_both_sides(adventure: Adventure) -> None:
    adventure.page(4, "### Grain store\n\nRats everywhere. The door is not locked.\n")
    adventure.area(gm_notes=["Rats everywhere. The door is locked."])
    report = adventure.report()
    assert report.missing == ('page 4, line 3: "The door is not locked."',)
    assert report.on_no_page == (
        'locations/mill.json: areas[a3].gm_notes: "The door is locked."',
    )


def test_prose_the_session_wrote_itself_is_on_no_page(adventure: Adventure) -> None:
    adventure.page(4, "When anyone moves the sacks, two rats attack.\n")
    encounter = {
        "id": "rats",
        "trigger": ["When anyone moves the sacks."],
        "opponents": [{"monster": "rat"}],
        "gm_notes": ["When anyone moves the sacks, two rats attack."],
    }
    adventure.area(encounters=[encounter])
    report = adventure.report()
    assert report.missing == ()
    assert report.on_no_page == (
        'locations/mill.json: areas[a3].encounters[rats].trigger: "When anyone moves the sacks."',
    )


def test_prose_is_looked_for_on_every_page_but_only_if_made_from_the_units(adventure: Adventure) -> None:
    adventure.page(4, "Rats everywhere.\n")
    adventure.page(9, "The rats came in spring.\n")
    adventure.area(gm_notes=["Rats everywhere. The rats came in spring."])
    adventure.write("rules/other.json", {
        "id": "other", "name": "Other", "source": {"pages": [9]}, "gm_notes": ["Invented."],
    })  # fmt: skip
    assert adventure.report(4).count == 0
    assert adventure.report(9).on_no_page == ('rules/other.json: gm_notes: "Invented."',)


def test_a_sidebar_that_became_read_aloud_text_is_the_most_serious_finding(adventure: Adventure) -> None:
    adventure.page(4, "Dust.\n\n:::sidebar\n**Running the Rats**\n\nThey flee.\n:::\n")
    adventure.area(gm_notes=["Dust."], read_aloud=[{"id": "enter", "text": ["They flee."]}])
    report = adventure.report()
    assert report.visibility == (
        'locations/mill.json: areas[a3].read_aloud[enter].text: "They flee.": '
        "players may get it, and page 4, line 6 prints it as a sidebar",
    )
    assert report.missing == () and report.on_no_page == ()
    assert coverage.format_report(report).startswith("MOST SERIOUS")


def test_a_leak_is_found_in_an_entity_that_names_no_page(adventure: Adventure) -> None:
    adventure.page(4, "The mayor is lying.\n")
    adventure.write("handouts/notice.json", {
        "id": "notice", "name": "Notice", "text": ["The mayor is lying. Ask at the hall."],
    })  # fmt: skip
    report = adventure.report()
    assert report.visibility == (
        'handouts/notice.json: text: "The mayor is lying.": '
        "players may get it, and page 4, line 1 prints it as text for the dungeon master",
    )


def test_invented_read_aloud_text_is_a_visibility_finding(adventure: Adventure) -> None:
    adventure.page(4, "Dust.\n")
    secret = {"id": "ring", "on_discovery": [{"id": "found", "text": ["An iron ring."]}]}
    adventure.area(gm_notes=["Dust."], secrets=[secret])
    report = adventure.report()
    assert report.visibility == (
        'locations/mill.json: areas[a3].secrets[ring].on_discovery[found].text: "An iron ring.": '
        "players may get it, and it is on no page",
    )
    assert report.on_no_page == ()


@pytest.mark.parametrize("block", ["read-aloud", "handout"])
def test_a_block_for_the_players_that_is_only_a_note_is_a_visibility_finding(
    adventure: Adventure, block: str
) -> None:
    adventure.page(4, f":::{block}\nSacks of grain.\n:::\n")
    adventure.area(gm_notes=["Sacks of grain."])
    report = adventure.report()
    assert report.visibility == (
        f'page 4, line 2: "Sacks of grain.": a {block} block, but only a note in the package, '
        "locations/mill.json: areas[a3].gm_notes",
    )
    assert report.missing == ()


def test_a_handout_that_is_also_a_description_is_no_finding(adventure: Adventure) -> None:
    adventure.page(4, ":::handout\nIt hums.\n:::\n")
    adventure.write("handouts/card.json", {"id": "card", "name": "Card", "text": ["It hums."]})
    adventure.write("items/lamp.json", {
        "id": "lamp", "name": "Lamp", "kind": "gear", "description": ["It hums."],
    })  # fmt: skip
    assert adventure.report().count == 0


def test_a_section_left_out_is_one_line(adventure: Adventure) -> None:
    adventure.page(4, "## Grain store\n\nDust.\n\n## Loft\n\nA bed. A chest.\n\n### Bed\n\nIt creaks.\n")
    adventure.page(5, "Fleas, too.\n\n## Yard\n\nNettles.\n")
    adventure.area(pages=(4, 5), gm_notes=["Dust. Nettles."])
    report = adventure.report(4, 5)
    assert report.missing == (
        'page 4, line 5: section "Loft": none of its 4 sentences is in the package',
    )


STAT_BLOCKS = """\
## Mill Rat

:::stat-block
**Mill Rat**

_Small beast, unaligned_

**Armour Class** 12

| STR | DEX |
| --- | --- |
| 7 (-2) | 15 (+2) |

### Actions

**_Bite:_** _Melee Attack Roll:_ +4, reach 1.5 m. Hit: 4 (1d4 + 2) Piercing damage.
:::

## Yard Goose

A bird of bad temper.

:::stat-block
**Yard Goose**

**Armour Class** 11

**_Hiss:_** Nobody sleeps.

**_Bite:_** _Melee Attack Roll:_ +4, reach 1.5 m. Hit: 1 Piercing damage.
:::
"""


def test_a_stat_blocks_values_are_not_compared_and_a_creature_left_out_is_one_line(
    adventure: Adventure,
) -> None:
    adventure.page(4, STAT_BLOCKS)
    adventure.monster("Mill Rat", "Melee Attack Roll: +4, reach 1.5 m. Hit: 4 (1d4 + 2) Piercing damage.")
    report = adventure.report()
    assert report.missing == (
        'page 4, line 19: section "Yard Goose": none of its 6 sentences is in the package',
    )
    assert report.count == 1


def test_a_stat_block_is_compared_with_its_own_creature(adventure: Adventure) -> None:
    """The goose's line is in the package, but with the rat."""
    adventure.page(4, STAT_BLOCKS)
    rat = "Melee Attack Roll: +4, reach 1.5 m. Hit: 4 (1d4 + 2) Piercing damage."
    adventure.monster("Mill Rat", rat)
    adventure.monster(
        "Yard Goose",
        rat,
        traits=[{"name": "Hiss", "text": ["Nobody sleeps."]}],
        description=["A bird of bad temper."],
    )
    assert adventure.report().missing == ('page 4, line 30: "1 Piercing damage."',)


def test_a_stat_block_under_another_name_is_found_by_its_paragraphs(adventure: Adventure) -> None:
    adventure.page(4, STAT_BLOCKS.split("## Yard Goose")[0])
    adventure.monster("Rat", "Melee Attack Roll: +4, reach 1.5 m. Hit: 4 (1d4 + 2) Piercing damage.")
    assert adventure.report().count == 0


def test_a_fix_is_applied_before_comparing(adventure: Adventure) -> None:
    adventure.page(4, "Sacks of grains<!-- fix: grains -> grain -->.\n")
    adventure.area(gm_notes=["Sacks of grain."])
    assert adventure.report().count == 0
    adventure.area(gm_notes=["Sacks of grains."])  # the unit was structured again, without the fix
    report = adventure.report()
    assert len(report.missing) == len(report.on_no_page) == 1


def test_a_fix_that_does_not_apply_is_a_finding(adventure: Adventure) -> None:
    adventure.page(4, "Sacks of grain<!-- fix: grains -> grain -->.\n")
    adventure.area(gm_notes=["Sacks of grain."])
    report = adventure.report()
    assert report.fixes == (
        'page 4, line 1: <!-- fix: grains -> grain -->: "grains" does not stand right before it',
    )
    assert report.count == 1


def test_a_sentence_that_runs_on_to_the_next_page_is_one_sentence(adventure: Adventure) -> None:
    adventure.page(4, "Behind the sacks\n<!-- continues -->\n")
    adventure.page(5, "<!-- continued -->\nsomething scurries.\n")
    adventure.area(gm_notes=["Behind the sacks something scurries."])
    assert adventure.report(4, 5).count == 0


def test_a_table_is_compared_by_its_cells(adventure: Adventure) -> None:
    adventure.page(4, "| d6 | Rumour |\n| --- | --- |\n| 1–3 | Lights at night. |\n| 4–6 | A ghost. |\n")
    adventure.write("tables/rumours.json", {
        "id": "rumours", "name": "Rumours", "source": {"pages": [4]}, "dice": "1d6",
        "rows": [
            {"range": [1, 3], "text": ["Lights at night."]},
            {"range": [4, 6], "text": ["A goat."]},
        ],
    })  # fmt: skip
    report = adventure.report()
    assert report.missing == ('page 4, line 4: "A ghost."',)
    assert report.on_no_page == ('tables/rumours.json: rows[1].text: "A goat."',)


def test_a_sentence_is_not_found_inside_a_word() -> None:
    assert coverage.contains("Sacks of grain", "Sacks of grain")
    assert not coverage.contains("Sacks of grains", "Sacks of grain")
    assert coverage.contains("Sacks of grains, sacks of grain.", "acks of grain.") is False


def test_sentences_end_at_a_stop_but_not_at_an_ordinal() -> None:
    text = "Für die 5. oder 6. Stufe. „Halt!“ Er ruft: Halt."
    assert [s for _, s in coverage.sentences(text)] == [
        "Für die 5. oder 6.", "Stufe.", "„Halt!“", "Er ruft:", "Halt.",
    ]  # fmt: skip


# The command, on the example.


@pytest.fixture
def example(tmp_path: Path) -> Path:
    """The example adventure as the content repository lays it out."""
    root = tmp_path / "the-old-mill"
    shutil.copytree(EXAMPLE, root)
    shutil.copytree(FIXTURE, root / "package")
    return root


def test_the_example_page_and_package(example: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before = {path: path.read_bytes() for path in example.rglob("*") if path.is_file()}
    assert coverage.main([str(example), "--pages", "4"]) == 1
    # What became a connection, a check or scaling is missing as prose, and rightly so.
    out = re.sub(r"(prose in ).*", r"\1FILES", capsys.readouterr().out)
    assert out == """\
Missing in the package (8)
  page 4, line 7: "A door leads out to the yard (A1), another to the grain store (A3)."
  page 4, line 7: "A ladder climbs to the loft (A4)."
  page 4, line 17: "A door leads back to the mill room (A2)."
  page 4, line 19: "When anyone moves the sacks, 1d4 + 1 mill rats attack."
  page 4, line 19: "If the party has three characters or fewer, there are only two."
  page 4, line 27: "A trapdoor down to the cellar (A5)."
  page 4, line 27: "A character who moves the sacks and succeeds on a DC 13 Wisdom (Perception) check finds it."
  page 4, line 27: "Then read:"

On no page (3)
  locations/old-mill.json: areas[a2].gm_notes: "The room is open to the rafters, so the map shows its upper half again on the loft floor, beside the loft."
  locations/old-mill.json: areas[a3].secrets[trapdoor].gm_notes: "A trapdoor down to the cellar."
  locations/old-mill.json: areas[a3].encounters[rats].trigger: "When anyone moves the sacks."

Not compared with the pages, because it names no source.pages: prose in FILES

11 findings: 0 visibility, 0 fixes, 8 missing, 3 on no page
"""
    assert {path: path.read_bytes() for path in example.rglob("*") if path.is_file()} == before


def test_the_command_exits_0_with_nothing_to_report(
    adventure: Adventure, capsys: pytest.CaptureFixture[str]
) -> None:
    adventure.page(4, "Dust.\n")
    adventure.area(gm_notes=["Dust."])
    assert coverage.main([str(adventure.root), "--pages", "4"]) == 0
    assert capsys.readouterr().out == "0 findings: 0 visibility, 0 fixes, 0 missing, 0 on no page\n"


def test_the_command_exits_2_when_something_cannot_be_read(
    example: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert coverage.main([str(example), "--pages", "4-5"]) == 2
    assert "Page 5 cannot be read" in capsys.readouterr().err
    (example / "package/monsters/mill-rat.json").write_text("{", encoding="utf-8")
    assert coverage.main([str(example), "--pages", "4"]) == 2
    assert "monsters/mill-rat.json: not JSON" in capsys.readouterr().err
    shutil.rmtree(example / "package")
    assert coverage.main([str(example), "--pages", "4"]) == 2
    with pytest.raises(SystemExit) as refused:
        coverage.main([str(example), "--pages", "5-3"])
    assert refused.value.code == 2


def test_pages_are_ranges_and_single_pages() -> None:
    assert coverage.page_numbers("3-5") == [3, 4, 5]
    assert coverage.page_numbers("69, 14-16,15") == [14, 15, 16, 69]
