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
| Page transcriptions | `sources/<adventure-id>/pages/<page>.md` in the content repository | yes, after proofreading |
| The package | `<adventure-id>/` in the content repository | yes, after review |
| Crops and text recognition output | a temporary folder | never; they are made again in seconds |
| The procedure, convention, prompts, tools | here | yes |

The session runs **in the content repository**, on a branch for the issue
being worked on. That repository's `CLAUDE.md` imports this one's, so the
hard rules hold there too. It reads this procedure from the checkout beside it,
`../dnd-ai-dungeon-master/docs/ingest/`.

## Before the first page of a book

1. **The adventure's id.** It is the package's id, the directory name and the
   `<adventure-id>` in `sources/`. It is a lowercase ASCII slug of the title,
   transliterated (`ä` → `ae`, `ß` → `ss`). Once something is committed, it
   does not change.
2. **The page offset.** Scan files are numbered by the scanner, and pages by
   the book. Find the offset once: open a scan with a printed page number and
   subtract. Every file in `sources/` uses the printed number.
3. **The order of units.** Read the book's table of contents and decide on
   the units, in reference order: the bestiary and the magic items first,
   then the locations. Each location goes with its areas, quests and handouts.
   A unit references only units before it, so each unit validates when it is
   added. Where two locations reference each other, the second one added
   resolves the first one's open finding.

## For each unit

A unit is one issue and one pull request in the content repository. A small
bestiary may be one unit; a large one is split by letter.

### 1. Choose the pages

List the book pages of the unit, and of any map it needs. Note them in the
issue.

### 2. Transcribe each page

The session follows [prompts/transcribe.md](prompts/transcribe.md) once per
page. It reads the page image and writes `sources/<adventure-id>/pages/<page>.md`.
Where a passage is hard to read, especially near the binding, it reads a crop
of that passage. It marks with `<!-- unsure: … -->` what it still cannot
read.

Crops are made with `ingest-crop` (#94) into a temporary folder: the two
columns of a page, or a box given in fractions of the page.

### 3. Cross-check against text recognition

A second, independent reading of the same page, on macOS only (#94):

```bash
ingest-recognise <scan> > /tmp/<page>.txt
ingest-compare sources/<adventure-id>/pages/<page>.md /tmp/<page>.txt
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
validate-adventure <adventure-id>
```

Its findings are fixed until only one kind is left: references to units that
are not ingested yet. Those are expected and are listed in the pull request.

Map regions and connections are estimated from the map image and reviewed
like everything else. A map or a handout image is cut from the scan as an
asset with its entry file: a map under `assets/maps/`, any other image under
`assets/art/`.

### 6. Decide what the book leaves open

The session does not decide these. It lists them for the maintainer, who
decides:

- **The book is inconsistent**: a label the text prints differently from the
  map, a number that contradicts another page. The decision goes into the
  package. If it is not obvious, it is also written in `gm_notes`.
- **The format has no field for it**: it stays prose in `gm_notes`, as the
  format intends. When the same thing recurs, the maintainer captures an
  `idea` issue in this repository, described in original words with an
  invented example, as the rule above every step requires.
- **The book leaves it to the dungeon master**: it stays prose.

### 7. Review and merge

The maintainer reviews the package diff in the content repository's pull
request. The pull request lists:

- the pages;
- the time per page;
- the decisions from step 6;
- the expected open findings.

The content repository's CI runs `validate-adventure` on every package
(nicoschmidt/dnd-ai-dungeon-master-content#3).

## When the format changes

A transcription does not depend on the format. When the schema gains a field,
the units it affects are structured again from their transcriptions (step 5).
No page is read again, and no proofreading is lost.
