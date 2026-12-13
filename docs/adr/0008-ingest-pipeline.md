# ADR-0008: A model transcribes the pages, a model structures the transcription, a human corrects both

- **Status:** accepted
- **Date:** 2026-12-13
- **Deciders:** Maintainer
- **Supersedes:** —
- **Superseded by:** —

## Context

An adventure reaches the engine as a package in the v1 format
([adventure-package.md](../adventure-package.md)), kept in the private content
repository ([ADR-0003](0003-adventure-content-separation.md)). The
maintainer's first adventure exists as a scan: one JPEG per page at 300 dpi,
in German, two columns, with boxes, sidebars, maps and a bestiary at the back.
Something has to turn that into a package, and ADR-0003 left open where the
intermediate output of that work lives.

The question was answered with a trial (#35) on one scene of the scan: five
pages, one location with eighteen areas, a two-floor map. Its input and output
stay in the content repository; what follows describes them without quoting.

What the trial showed:

- **Characters are not the problem.** Local text recognition (Apple's Vision
  framework, about 6 seconds a page) had a token error rate of 0.9 % on a page
  against the maintainer's own transcription. A model reading the page image
  agreed with it word for word on a second page, except where the recognition
  was wrong. Both kept a misprint of the book rather than silently fixing it.
- **Text recognition loses lines without saying so.** On a page whose left
  column runs into the binding's shadow, it dropped three whole lines and cut
  the first letters off a dozen others. The model, reading the same image, read
  all of them.
- **Visibility lives in the typography, and only the image has it.** The pages
  carry two kinds of box: shaded boxes to read aloud, and framed sidebars for the
  dungeon master only. Text recognition returns both as plain lines. The model
  told them apart on every page, and turned the sentences that make a
  read-aloud block depend on an earlier outcome into blocks with a condition
  (`when`).
- **The schema held.** The scene's package passed the schema layer with no
  finding. Every package-check finding (17) was a reference to content outside
  the scene: monsters from the bestiary, magic items, the neighbouring
  locations. A location validates only together with what it names.
- **A human is needed where the book itself is inconsistent or the schema has
  no field**: a heading that prints an area label differently from its map;
  five of six encounters whose number of opponents is "per character"; three
  areas that appear on both floors of the map; an encounter that happens when
  the party leaves; an event a day later at another location.
- **Speed.** The model needed well under a minute per page to transcribe and
  under two minutes to structure the scene. The human time is in proofreading
  and in the decisions above. It was not measured in the trial and is the
  number to watch in the first real scene.

## Decision drivers

- Read-aloud text and the dungeon master's notes must come apart as the book
  separates them, by its typography, not by a later guess (ADR-0003, #35).
- A correction is made once and survives every re-run of a later step.
- A human checks text against the page, which is easiest in prose and hardest
  in JSON.
- Nothing from the book reaches the public repository, including the
  pipeline's prompts, examples and tests.
- One person, spare time: as little to build before the first scene is
  playable as will do.

## Options considered

### Option A: Text recognition, then a model structures the text

Local OCR produces plain text per page; a model structures it into package
files.

- Good: cheap, local, deterministic; characters are accurate.
- Bad: the typography that carries visibility is gone before the model sees
  it, so the model would have to guess which paragraph is read aloud.
- Bad: lines dropped near the binding go unnoticed.

### Option B: A model transcribes each page to Markdown, a model structures the transcription

A vision-capable model reads each page image and writes one Markdown file per
page, marking what the typography means: read-aloud boxes, sidebars, headings,
bold names (which point at stat blocks), italic spells and items, lists. A
human proofreads the transcription against the page. A model then structures
the transcription of one unit — the bestiary, the items, one location — into
package files; `validate-adventure` checks them, and the human reviews the
diff.

- Good: visibility comes from the image; the transcription is the one place a
  human compares text with the page, in prose.
- Good: the transcription is a checkpoint. Structuring can be re-run, or redone
  when the schema gains a field, without reading the pages again or losing a
  correction.
- Bad: two model steps per page, and a format for the transcription to define.
- Bad: a model can change a word without saying so. The trial did not see it
  happen; nothing in the option catches it.

### Option C: A model goes from the page image straight to package files

- Good: one step.
- Bad: every correction is made in JSON, and is lost when the step is re-run;
  proofreading text against the page happens inside JSON strings.

### Option D: The maintainer transcribes, a model structures

- Good: the most reliable text.
- Bad: the most human time, spent on the part the trial showed a model does
  well.

### How the model steps run

- **In a Claude Code session in the content repository**, following a
  procedure committed here, on the maintainer's subscription. The maintainer
  is in the loop anyway, and it needs no code beyond the deterministic tools.
- **As a headless script** on the Agent SDK or an API key: worth it once whole
  books are ingested and the interactive procedure has become repetitive.

## Decision

We choose **Option B, run interactively in a Claude Code session in the content
repository, with local text recognition as a cross-check**.

The cross-check addresses Option B's weak point: a second, independent reading
of the same page. A diff of the two lists every word where they disagree, which
is where the proofreader looks first. The trial showed the two disagree
rarely, and when they do the cause is either a recognition error or a line it
dropped — both of which the diff makes visible.

In detail:

1. **Pages.** The scans stay outside every repository, in the maintainer's own
   copy in the project folder. They are the source the maintainer owns, they
   are large, and nothing needs their history.
2. **Transcription.** One Markdown file per book page in the content
   repository, `sources/<adventure-id>/pages/<page>.md`, in a convention this
   repository documents: Markdown plus fenced blocks for read-aloud text and
   for sidebars. It is the corrected layer: committed, reviewed, and the input
   of every later step. Raw recognition output is not kept; it is regenerated
   in seconds.
3. **Structuring.** By unit, in reference order: the bestiary and the items
   first, then each location with its areas, quests and handouts, so that each
   unit validates when it is added. Map regions and connections are estimated
   from the map image and reviewed like everything else.
4. **Checking.** `validate-adventure` on every change, in the content
   repository's CI as well (`nicoschmidt/dnd-ai-dungeon-master-content#3`).
5. **What lives here.** The procedure, the transcription convention, the
   prompts, and small deterministic tools — rendering page images and crops,
   the recognition cross-check, the diff of two readings. Every example in them
   is original content written for this project.

What the book cannot express in v1 stays prose, as the format intends, and
becomes a schema issue when it recurs: the trial's candidates are listed under
follow-up.

## Consequences

- The first scene can be ingested with almost no code: a procedure, a
  convention, and a few small tools.
- A correction lives in the transcription or in the package diff, both in the
  content repository's history.
- The maintainer's time goes into proofreading and into the decisions the book
  leaves open. If proofreading a page takes longer than transcribing it by
  hand would, Option D was the better choice; the first real scene measures it.
- The cross-check uses Apple's Vision framework, so it runs on macOS only. The
  maintainer works on macOS; on another machine the step is skipped, not
  replaced.
- The model reads the book on the maintainer's subscription, for the
  maintainer's own use. If the pipeline ever runs unattended, the credential
  question of [ADR-0007](0007-model-credentials.md) is asked again.
- Revisit when a whole book is ingested: if the interactive procedure has
  become a routine, it is time for a script. The idea of transcribing with a
  headless script is captured in #92.

## Follow-up

- The ingest procedure in this repository: the transcription convention, the
  prompts, the steps, with an original example page.
- The deterministic tools: page images and crops, the recognition cross-check,
  the diff of two readings.
- In the content repository: the `sources/` layout in its documentation, and
  the trial's transcriptions and scene package committed there.
- Schema 1.1 candidates from the trial, each an issue against
  [adventure-package.md](../adventure-package.md):
  - an opponent count per character, with an addition and a maximum;
  - an area shown on more than one map or floor;
  - encounters when the party leaves a location.
