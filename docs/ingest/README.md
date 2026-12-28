# Ingesting an adventure

This is how a scanned adventure becomes an adventure package
([adventure-package.md](../adventure-package.md)), as decided in
[ADR-0008](../adr/0008-ingest-pipeline.md). It is written for the maintainer
and for the Claude Code session that does the model steps with them.

| File | What it is |
| --- | --- |
| this file | the procedure, step by step |
| [transcription.md](transcription.md) | the convention a page transcription follows |
| [prompts/transcribe.md](prompts/transcribe.md) | what the session does to transcribe a page |
| [prompts/structure.md](prompts/structure.md) | what the session does to turn transcriptions into package files |
| [example/](example/README.md) | one page of the example adventure, from transcription to package |

## The rule above every step

Nothing from the book leaves the content repository and the maintainer's own
copy of the scan. Not a word, an excerpt, a summary or a name reaches this
repository, its issues, its pull requests, or a commit message here
([CLAUDE.md](../../CLAUDE.md), ADR-0003). When something learnt from a book
should change the engine or the schema, it is written up here in original
words, with an invented example.

## Where things are

| What | Where | Committed |
| --- | --- | --- |
| The scans | the maintainer's copy in the project folder, outside every repository | never |
| Page transcriptions | `adventures/<adventure-id>/sources/pages/<page>.md` in the content repository | yes, after proofreading |
| The package | `adventures/<adventure-id>/package/` in the content repository, beside the transcriptions | yes, after review |
| Crops and text recognition output | a temporary folder | never; they are made again in seconds |
| The procedure, convention, prompts, tools | here | yes |

The session runs **in the content repository**, on a branch for the issue
being worked on. That repository's `CLAUDE.md` imports this one's, so the
hard rules hold there too. It reads this procedure from the checkout beside it,
`../dnd-ai-dungeon-master/docs/ingest/`.

## Before the first page of a book

1. **The adventure's id.** It is the package's id and the name of the
   adventure's directory, `adventures/<adventure-id>/`, which holds the
   package in `package/` and the transcriptions in `sources/pages/`. It is a
   lowercase ASCII slug of the title, transliterated (`ä` → `ae`, `ß` → `ss`).
   Once something is committed, it does not change.
2. **The page offset.** Scan files are numbered by the scanner, and pages by
   the book. Find the offset once: open a scan with a printed page number and
   subtract. Every file in `sources/pages/` uses the printed number.
3. **The order of units.** Read the book's table of contents and decide on
   the units, in reference order: the bestiary and the magic items first,
   then the locations. Each location goes with its areas, quests and handouts.
   A unit references only units before it, so each unit validates when it is
   added. Where two locations reference each other, the second one added
   resolves the first one's open finding.
4. **The tools.** In the content repository's virtual environment, install
   the engine with its ingest extra, from the checkout beside it:
   `pip install -e '../dnd-ai-dungeon-master[ingest]'`. That provides
   `validate-adventure` and the five ingest commands ([below](#the-tools)).

## For each unit

A unit is one issue and one pull request in the content repository. A small
bestiary may be one unit; a large one is split by letter.

### 1. Choose the pages

List the book pages of the unit, and of any map it needs. Note them in the
issue.

### 2. Transcribe each page

The session follows [prompts/transcribe.md](prompts/transcribe.md) once per
page. It reads the page image and writes
`adventures/<adventure-id>/sources/pages/<page>.md`.
Where a passage is hard to read, especially near the binding, it reads a crop
of that passage. It marks with `<!-- unsure: … -->` what it still cannot
read.

Crops are made with `ingest-crop` into a temporary folder: the two columns
of a page, or a box given in fractions of the page from its top left:

```bash
ingest-crop <scans> --page 16 --offset 2 --columns
ingest-crop <scans> --page 16 --offset 2 --box 0.05 0.40 0.45 0.20
```

### 3. Cross-check against text recognition

A second, independent reading of the same page, on macOS only:

```bash
ingest-recognise <scans> --page 16 --offset 2 --language de-DE > "$TMPDIR/016.tsv"
ingest-compare adventures/<adventure-id>/sources/pages/016.md "$TMPDIR/016.tsv"
```

`ingest-compare` lists every word where the two readings disagree, and every
run of words one of them has and the other lacks. The session checks each
difference against the image and corrects the transcription where it was
wrong. It leaves it where the recognition was wrong. The trial for ADR-0008
showed both kinds of error: recognition misreads single characters and drops
whole lines near the binding, while the model rarely disagrees with a clean
recognition. On another system, the step is skipped and noted in the pull
request.

### 4. Proofread

The maintainer reads the transcription against the page. The cross-check's
list is where to look first, then every `<!-- unsure -->`. Look especially at:

- **visibility**: is every `:::read-aloud` block a read-aloud box on the page,
  and every box a block? This decides what the table hears;
- **numbers**: DCs, dice, counts, hit points, page references;
- **labels and names**: as printed, even where the book is inconsistent, with
  a `<!-- note -->` where it is.

When this step is done, no `<!-- unsure -->` is left. The transcriptions are
committed on the unit's branch, in a commit of their own, so that the
structuring diff can be read separately.

**Note the time.** How long proofreading a page takes is the number ADR-0008
did not measure and that decides whether this procedure is worth it. Write it
in the pull request: minutes per page, and for what kind of page.

### 5. Structure the unit

The session follows [prompts/structure.md](prompts/structure.md). It reads
the unit's transcriptions and the format, writes the package files, and runs:

```bash
validate-adventure adventures/<adventure-id>/package
```

Its findings are fixed until only one kind is left: references to units that
are not ingested yet. Those are expected and are listed in the pull request.

Then it compares the package with the unit's pages:

```bash
ingest-coverage adventures/<adventure-id> --pages 3-5
```

This lists every sentence of the pages that is not in the package, and every
sentence of the package that is on no page. First of all it lists text the
players may get that the page does not set as read-aloud text or a handout,
and such text that is only a note in the package. The session corrects what is
a mistake. The rest is for the maintainer to judge in the review: an
instruction to read a box aloud is rightly missing, and so is a sentence that
became a connection. A `trigger` the session wrote itself is rightly on no page.

A map or a handout image is cut from the scan as an
asset with its entry file: a map under `assets/maps/`, any other image under
`assets/art/`.

Map regions and connections are estimated from the map image and reviewed
like everything else. For the regions, the session reads the fractions off a
grid drawn on the map, and on a part of it where areas are small:

```bash
ingest-regions <map image> --grid
ingest-regions <map image> --grid --box 0.3 0.3 0.3 0.25
```

Then it draws the regions it wrote, looks at them and corrects them:

```bash
ingest-regions adventures/<adventure-id>/package old-mill
```

### 6. Decide what the book leaves open

The session does not decide these. It lists them for the maintainer, who
decides:

- **The book is inconsistent**: a label the text prints differently from the
  map, a number that contradicts another page. The decision goes into the
  package. If it is not obvious, it is also written in `gm_notes`.
- **The book has a misprint**: once decided, it is recorded in the
  transcription as a [`fix`](transcription.md#decided-fixes), right after the
  printed text. The package gets the corrected text, and so does every later
  run of step 5.
- **The format has no field for it**: it stays prose in `gm_notes`, as the
  format intends. When the same thing recurs, the maintainer captures an
  `idea` issue in this repository, described in original words with an
  invented example, as the rule above every step requires.
- **The book leaves it to the dungeon master**: it stays prose.

### 7. Review and merge

The maintainer reviews the package diff in the content repository's pull
request, and an area's regions by looking at them on the map, not by reading
the fractions. The players' map is drawn from them, so a wrong one is seen at the
table:

```bash
open $(ingest-regions adventures/<adventure-id>/package old-mill)
```

The pull request lists:

- the pages;
- the time per page;
- the decisions from step 6;
- how many findings of each kind `ingest-coverage` has;
- the expected open findings.

The content repository's CI runs `validate-adventure` on every package
(nicoschmidt/dnd-ai-dungeon-master-content#3).

## The tools

Five commands, none of which calls a model and none of which writes into a
repository. `ingest-crop` and `ingest-recognise` take either one page image or a
folder of scans with `--page` (the printed page) and `--offset` (scan number
minus printed page).
In a folder, the scan of a page is the image whose file name ends in the
number `page + offset`, such as `Scan-18.jpg`.

| Command | Does | Exit status |
| --- | --- | --- |
| `ingest-crop` | Writes PNG crops: `--columns` for both columns, each reaching a little past the middle, or `--box X Y W H`. They go to `--out`, which must be outside every repository, or by default to a new temporary folder. It prints the files written. | 0 written, 2 refused |
| `ingest-recognise` | Reads the page with Apple's Vision framework and prints one line per recognised line, in reading order: `x`, `y`, `w`, `h` and the text, tab separated, as fractions of the page from its top left. Reading order is down the left column, then down the right; a line spanning both columns starts a new band. `--language` repeats, and without it the language is detected. The first run compiles a small Swift program into `~/Library/Caches/dnd-ai-dungeon-master/`, which takes about half a minute; after that, a page takes about a second. | 0 read, 2 failed, 3 not on macOS |
| `ingest-compare` | Compares a transcription with `ingest-recognise` output, or with plain text, word by word. Markup, comments and punctuation are ignored, and a recognised word hyphenated at a line end is joined. It lists each difference with its line in the transcription, then the count. | 0 no difference, 1 differences, 2 a file cannot be read |
| `ingest-coverage` | Compares the transcriptions of `--pages`, such as `3-5` or `14-18,69`, with the package, sentence by sentence and in both directions ([below](#what-ingest-coverage-compares)). It writes nothing. | 0 nothing to report, 1 findings, 2 something cannot be read |
| `ingest-regions` | Draws every region of a location's areas on its map, one PNG for each map: a box in the area's colour, with its label, or its id if it has none. An area without a region is named on standard error. `--grid` adds a line at every 0.01 of the map, labelled at every 0.05, and then also takes a single image that is in no package. The labels along the top and bottom are fractions of the width, those along the sides of the height. `--box X Y W H` draws only a part; its labels are still fractions of the whole map. A small image is enlarged. `--out` is as for `ingest-crop`. It cannot read an SVG. | 0 written, 2 refused |

Running heads, page numbers and footers appear in the recognition but not in
the transcription, so they show up as "only in the recognition" at the start
or end. That is expected. So is a word with a real hyphen that the print
breaks at that hyphen, such as `half-` and `empty` on the next line: the
recognition joins it like a soft hyphen, and the comparison lists it.

### What `ingest-coverage` compares

It reports four kinds of finding, the most serious first:

1. **Visibility.** Text in `read_aloud`, `on_discovery` or a handout that comes
   from no `:::read-aloud` or `:::handout` block, and such a block that is only
   a note in the package.
2. **Fixes that do not apply**, because the printed text does not stand right
   before the comment.
3. **Missing in the package.** A sentence of the pages that is in no entity. A
   section of which nothing is in the package, such as a creature left out on
   purpose, is one line.
4. **On no page.** A sentence of prose in an entity or area made from these
   pages, by its `source.pages`, that no transcription of the adventure has.
   Prose that names no `source.pages` cannot be compared this way. The output
   names the files it is in.

Emphasis and the line breaks of the file are ignored. Every word and
punctuation mark counts. It does not compare:

- headings, a sidebar's title, and a run-in head such as `**Rats.**`, which
  become names and ids;
- the header row of a table, and cells without a letter;
- in a stat block, anything but the paragraphs with a run-in head, such as
  traits and actions. So a second paragraph of a trait that was dropped is not
  reported, and neither is a printed value.

A stat block is compared with the monster of the same name, because creatures
share their formulas. Where there is no such monster, each of its paragraphs
has to be in the package as a whole.

### Copying prose from a transcription

`dungeon_master.ingest.transcription` reads a page the way `ingest-coverage`
does: without comments, and with its fixes applied. The structuring session
copies prose with it instead of typing it.

```python
from pathlib import Path
from dungeon_master.ingest.transcription import read_page

page = read_page(Path("adventures/the-old-mill"), 4)
[p.text for p in page.paragraphs]          # every paragraph; p.line, p.block
page.paragraph("Rats everywhere.").text    # the one that starts like this
page.paragraph("**Trapdoor.**").body       # without its run-in head
```

`paragraph` fails if no paragraph of the page starts like that, or several do.

## When the format changes

A transcription does not depend on the format. When the schema gains a field,
the units it affects are structured again from their transcriptions (step 5).
No page is read again, and no proofreading is lost.
