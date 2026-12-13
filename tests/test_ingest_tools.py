"""The deterministic ingest tools (#94): crops, text recognition's reading order, the comparison.

Every page here is generated or written for this test; no scan is read. Text
recognition itself (Apple's Vision framework) is not run: a stand-in returns its
output, so the tests run on every system.
"""

from pathlib import Path

import pytest
from PIL import Image

from dungeon_master.ingest import compare, crop, recognise
from dungeon_master.ingest.compare import Word, recognition_words, transcription_words
from dungeon_master.ingest.crop import Box, columns
from dungeon_master.ingest.pages import IngestError, refuse_repository, resolve_scan
from dungeon_master.ingest.recognise import Line, reading_order

# Pages.


@pytest.fixture
def scans(tmp_path: Path) -> Path:
    folder = tmp_path / "scans"
    folder.mkdir()
    for number in (17, 18, 19):
        (folder / f"Scan-{number:02d}.jpg").write_bytes(b"")
    (folder / "notes.txt").write_text("18")
    return folder


def test_a_book_page_finds_its_scan_by_the_offset(scans: Path) -> None:
    assert resolve_scan(scans, page=16, offset=2) == scans / "Scan-18.jpg"


def test_an_image_is_used_as_given(scans: Path) -> None:
    assert resolve_scan(scans / "Scan-17.jpg", page=None, offset=0) == scans / "Scan-17.jpg"


def test_a_page_without_a_scan_is_refused(scans: Path) -> None:
    with pytest.raises(IngestError, match="No scan numbered 40"):
        resolve_scan(scans, page=38, offset=2)


def test_two_scans_with_the_same_number_are_refused(scans: Path) -> None:
    (scans / "Scan-18-again.png").write_bytes(b"")
    with pytest.raises(IngestError, match="More than one scan numbered 18"):
        resolve_scan(scans / ".." / "scans", page=16, offset=2)


def test_a_folder_needs_a_page(scans: Path) -> None:
    with pytest.raises(IngestError, match="--page"):
        resolve_scan(scans, page=None, offset=2)


def test_nothing_is_written_into_a_repository(tmp_path: Path) -> None:
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    with pytest.raises(IngestError, match="inside the repository"):
        refuse_repository(tmp_path / "repo" / "crops")
    refuse_repository(tmp_path / "elsewhere")


# Crops.


@pytest.fixture
def page(tmp_path: Path) -> Path:
    """A 200 × 100 page: red left half, blue right half, a green square at (20, 60)."""
    image = Image.new("RGB", (200, 100), "red")
    image.paste("blue", (100, 0, 200, 100))
    image.paste("green", (20, 60, 30, 70))
    path = tmp_path / "Scan-06.png"
    image.save(path)
    return path


def test_columns_reach_past_the_middle_so_no_word_in_the_gutter_is_cut(
    page: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    assert crop.main([str(page), "--columns", "--out", str(out)]) == 0
    with Image.open(out / "Scan-06-left.png") as left, Image.open(out / "Scan-06-right.png") as right:
        assert left.size == (104, 100)
        assert right.size == (104, 100)
        assert left.getpixel((0, 0)) == (255, 0, 0)
        assert left.getpixel((103, 0)) == (0, 0, 255)  # 4 px into the right half
        assert right.getpixel((0, 0)) == (255, 0, 0)  # starts 4 px before the middle
        assert right.getpixel((103, 99)) == (0, 0, 255)


def test_a_box_is_cut_at_its_place_on_the_page(page: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert crop.main([str(page), "--box", "0.1", "0.6", "0.05", "0.1", "--out", str(out)]) == 0
    with Image.open(out / "Scan-06-box.png") as box:
        assert box.size == (10, 10)
        assert {box.getpixel((x, y)) for x in range(10) for y in range(10)} == {(0, 128, 0)}


def test_a_crop_by_book_page_is_named_after_the_page(page: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert crop.main([str(page.parent), "--page", "4", "--offset", "2", "--columns", "--out", str(out)]) == 0
    assert sorted(path.name for path in out.iterdir()) == ["page-004-left.png", "page-004-right.png"]


def test_a_crop_without_out_goes_to_a_new_temporary_folder(
    page: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert crop.main([str(page), "--columns"]) == 0
    written = [Path(line) for line in capsys.readouterr().out.splitlines()]
    assert [path.name for path in written] == ["Scan-06-left.png", "Scan-06-right.png"]
    assert all(path.exists() and "ingest-crop-" in path.parent.name for path in written)


def test_a_crop_into_a_repository_is_refused(page: Path, tmp_path: Path) -> None:
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    assert crop.main([str(page), "--columns", "--out", str(tmp_path / "repo" / "crops")]) == 2
    assert not (tmp_path / "repo" / "crops").exists()


@pytest.mark.parametrize("box", [(-0.1, 0, 0.5, 0.5), (0.6, 0, 0.5, 0.5), (0, 0, 0, 0.5)])
def test_a_box_outside_the_page_is_refused(box: tuple[float, float, float, float]) -> None:
    with pytest.raises(IngestError):
        Box(*box)


def test_columns_are_two_halves_with_an_overlap() -> None:
    left, right = columns(overlap=0.0)
    assert (left.x, left.w, right.x, right.w) == (0.0, 0.5, 0.5, 0.5)


# Text recognition.

TWO_COLUMNS = [
    Line(0.55, 0.30, 0.40, 0.02, "right two"),
    Line(0.05, 0.10, 0.40, 0.02, "left one"),
    Line(0.55, 0.10, 0.40, 0.02, "right one"),
    Line(0.05, 0.30, 0.40, 0.02, "left two"),
    Line(0.05, 0.50, 0.90, 0.03, "A Heading Across The Page"),
    Line(0.55, 0.60, 0.40, 0.02, "right three"),
    Line(0.05, 0.60, 0.40, 0.02, "left three"),
    Line(0.45, 0.95, 0.10, 0.02, "4"),
]


def test_reading_order_is_down_the_left_column_then_the_right() -> None:
    assert [line.text for line in reading_order(TWO_COLUMNS)] == [
        "left one",
        "left two",
        "right one",
        "right two",
        "A Heading Across The Page",
        "left three",
        "4",
        "right three",
    ]


def test_the_recognisers_output_is_printed_in_reading_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = []

    def stand_in(scan: Path, languages: object) -> str:
        calls.append((scan.name, list(languages)))
        return "garbage line\n" + recognise.format_lines(TWO_COLUMNS[:4])

    scan = tmp_path / "Scan-06.png"
    scan.write_bytes(b"")
    status = recognise.main(
        [str(tmp_path), "--page", "4", "--offset", "2", "--language", "de-DE"],
        recogniser=stand_in,
        platform="darwin",
    )
    assert status == 0
    assert calls == [("Scan-06.png", ["de-DE"])]
    printed = recognise.parse(capsys.readouterr().out)
    assert [line.text for line in printed] == ["left one", "left two", "right one", "right two"]


def test_recognition_says_it_runs_on_macos_only_elsewhere(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def never(scan: Path, languages: object) -> str:
        raise AssertionError("the recogniser must not run")

    status = recognise.main([str(tmp_path)], recogniser=never, platform="linux")
    assert status == recognise.NOT_HERE
    assert "macOS only" in capsys.readouterr().err


def test_the_swift_script_ships_with_the_package() -> None:
    from importlib import resources

    assert (resources.files("dungeon_master.ingest") / "recognise.swift").is_file()


# Comparison.

PAGE = """\
<!-- continued -->
### A3. Grain store

:::read-aloud
Sacks of grain, gnawed open. Something scurries behind them.
:::

**Rats.** When anyone moves the sacks, 1d4 + 1 **mill rats** attack.

- a _rusty_ key
<!-- note: the map labels this room A4 -->
"""

RECOGNISED = """\
A3. Grain store
Sacks of grain, gnawed open. Some-
thing scurries behind them.
Rats. When anyone moves the sacks, 1d4 + 1 mill rats attack.
• a rusty key
"""


def differences(page: str, recognised: str) -> list[str]:
    return [d.describe() for d in compare.compare(transcription_words(page), recognition_words(recognised))]


def test_an_identical_page_has_no_difference() -> None:
    assert differences(PAGE, RECOGNISED) == []


def test_markup_and_comments_are_not_words() -> None:
    words = [word.text for word in transcription_words(PAGE)]
    assert words[:4] == ["A3", "Grain", "store", "Sacks"]
    assert "read" not in words and "aloud" not in words and "note" not in words
    assert "rusty" in words


def test_words_keep_their_line_in_the_transcription() -> None:
    words = transcription_words(PAGE)
    assert Word("Sacks", 5) in words
    assert Word("Rats", 8) in words


def test_a_word_hyphenated_at_a_line_end_is_joined() -> None:
    assert "Something" in recognition_words(RECOGNISED)
    assert recognition_words("half-\nEmpty") == ["half", "Empty"]


def test_a_changed_word_is_listed_with_its_line() -> None:
    assert differences(PAGE, RECOGNISED.replace("sacks,", "socks,")) == [
        'line 8: differs: "sacks" | recognition: "socks"'
    ]


def test_a_line_the_recognition_dropped_is_listed() -> None:
    dropped = RECOGNISED.replace("Rats. When anyone moves the sacks, 1d4 + 1 mill rats attack.\n", "")
    assert differences(PAGE, dropped) == [
        'line 8: only in the transcription: "Rats When anyone moves the sacks 1d4 1 mill rats attack"'
    ]


def test_words_the_transcription_lacks_are_listed_after_their_line() -> None:
    assert differences(PAGE, RECOGNISED + "Page 4\n") == ['after line 10: only in the recognition: "Page 4"']
    assert differences(PAGE, "The Old Mill\n" + RECOGNISED) == [
        'before line 1: only in the recognition: "The Old Mill"'
    ]


def test_compare_reads_recogniser_output_and_exits_by_the_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    page = tmp_path / "004.md"
    page.write_text(PAGE, encoding="utf-8")
    lines = [Line(0.05, 0.05 * n, 0.4, 0.02, text) for n, text in enumerate(RECOGNISED.splitlines())]
    same = tmp_path / "same.tsv"
    same.write_text(recognise.format_lines(lines), encoding="utf-8")
    other = tmp_path / "other.txt"
    other.write_text(RECOGNISED.replace("rusty", "rustv"), encoding="utf-8")

    assert compare.main([str(page), str(same)]) == 0
    assert capsys.readouterr().out == "0 differences\n"
    assert compare.main([str(page), str(other)]) == 1
    assert capsys.readouterr().out == 'line 10: differs: "rusty" | recognition: "rustv"\n1 difference\n'
    assert compare.main([str(page), str(tmp_path / "missing.tsv")]) == 2


def test_the_compiled_recogniser_is_reused_from_the_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hashlib
    from importlib import resources

    source = (resources.files("dungeon_master.ingest") / "recognise.swift").read_bytes()
    program = tmp_path / f"recognise-{hashlib.sha256(source).hexdigest()[:16]}"
    program.write_bytes(b"")
    monkeypatch.setattr(recognise.shutil, "which", lambda name: f"/usr/bin/{name}")

    def no_compiling(*args: object, **kwargs: object) -> None:
        raise AssertionError("a cached program must not be compiled again")

    monkeypatch.setattr(recognise.subprocess, "run", no_compiling)
    assert recognise.compiled_recogniser(cache=tmp_path) == program
