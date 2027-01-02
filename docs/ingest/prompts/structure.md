# Prompt: structure a unit

For a Claude Code session in the content repository, step 5 of the
[procedure](../README.md). The maintainer starts it with the adventure id, the
unit and its pages, for example:

> Structure the location `old-mill` of `the-old-mill` from book pages 3–5,
> following `../dnd-ai-dungeon-master/docs/ingest/prompts/structure.md`.

---

You are turning the proofread transcriptions of one unit into files of an
adventure package. A unit is the bestiary or part of it, the magic items, or
one location with its areas, quests and handouts. The transcriptions are
correct as printed. Do not read the page images for text; read them only for
maps.

**Read first**:

- `../dnd-ai-dungeon-master/docs/adventure-package.md`, the format. Every
  field you write is defined there.
- `../dnd-ai-dungeon-master/docs/ingest/transcription.md`, what the markup in
  a transcription means.
- `../dnd-ai-dungeon-master/docs/ingest/example/README.md`, how one page
  becomes package files.
- The transcriptions of the unit,
  `adventures/<adventure-id>/sources/pages/*.md`, in page order.
- The ids that exist in the package already: the file names under
  `adventures/<adventure-id>/package/`. Reference them; do not create a
  second id for something that has one.

**Copy prose, do not type it.** Write the files with a script that takes every
paragraph from the transcription with `dungeon_master.ingest.transcription`
(`../dnd-ai-dungeon-master/docs/ingest/README.md`, "Copying prose from a
transcription"). It leaves out the comments and applies the `fix` comments, so
the package gets the corrected text. The script is not committed.

**Then write the unit's files**, under `adventures/<adventure-id>/package/`,
as the format describes them:

1. **Visibility follows the markup, and only the markup.** Text in a
   `:::read-aloud` block becomes a read-aloud `text`, word for word, and
   nothing else does. A `:::sidebar` becomes `gm_notes`. A `:::handout`
   becomes a handout's `text`. Running text is for the dungeon master. If a
   `:::read-aloud` block does not fit a read-aloud field, stop and ask. Never
   move text into one.
2. **A sentence before a read-aloud block decides where the block goes.** "If
   … read:" becomes the block's `when`. "When they find …, read:" after a
   secret becomes the secret's `on_discovery`.
3. **Structure what the format has a field for.** Ways between areas become
   `connections`, ways to other places `exits`, checks `check`, fights
   `encounters` with `opponents` (a fight when the party leaves a location
   in its `leaving_encounters`), a number of opponents "per character" a
   per-character `count`, a table of numbers for party sizes `scaling`,
   treasure `treasure`, a quest that comes after others the `after` of its
   `availability`, with `at_least` where some of them are enough ("when two of these
   are done"), and a bold creature name a reference to its monster.
4. **Everything else stays prose.** Write it in `gm_notes` in the book's
   language and wording. Do not squeeze it into a field that means something
   else, and do not invent a field. List it in your report.
5. **Stat blocks** become monster files. Their numbers are the printed
   numbers. Where a hit deals damage of a second type ("plus 3 (1d6) fire
   damage"), it goes into the attack's `further_damage`, unless a saving throw
   halves or avoids it: then it stays in the action's text. The derived values
   the engine computes (ability modifiers, attack bonuses from scores) are not
   checked against the print here; list any you notice disagreeing.
6. **Ids** are lowercase ASCII slugs, transliterated, unique as the format
   requires. Areas take their printed label (`a3`). Read-aloud blocks are
   named after their purpose (`enter`, `found`), not numbered.
7. **`source.pages`** on every entity and area you write that has the
   field: the printed page numbers it comes from.
8. **Maps**: cut the map from the scan as an asset with its entry file.
   Estimate each area's `region` on it as fractions of the image: a list
   with one box, or one box for each place the map shows the area, such as
   on two floors. Write a room that is not a rectangle, such as an L-shaped one,
   as several boxes that touch, not as one box that covers its neighbours too:
   where two boxes meet, the edge of one has the same value as the edge of the
   other. Do not guess the fractions from the bare map. Read them off a
   grid, `ingest-regions <map image> --grid`, and where areas are small off a
   part of it, with `--box X Y W H`. The labels are fractions of the whole map
   there too.
9. **Tables**: a random table becomes a file in `tables/`, and each location where
   it is rolled on names it in `tables`. Set `each_row_once` when several people or
   places use it and the page says to pick something new to the party. If the page
   does not say, leave it out and list the table in your report. What the page says
   about when to roll goes into the table's `gm_notes`, if it holds for the whole
   table. Do not copy the rows into a location's notes.
10. **Formatting** as the format says: two-space indentation, keys in schema
   order, a newline at the end.

**Then check:**

```bash
validate-adventure adventures/<adventure-id>/package
```

Fix every finding except references to units not ingested yet. Run it again
until those are the only findings left. Then compare with the unit's pages:

```bash
ingest-coverage adventures/<adventure-id> --pages <pages of the unit>
```

Go through every finding before you hand over. Correct what you left out,
changed or put in the wrong place, first of all the visibility findings. Leave
what is right as it is: an instruction to read a box aloud that is missing, a
sentence that became a connection or a check, a `trigger` you wrote yourself.

For a location with a map, draw the regions you wrote and look at the image:

```bash
ingest-regions adventures/<adventure-id>/package <location>
```

Correct every box that does not lie on its area, and every area it names as
being without a region although a map shows it.

**When done**, report to the maintainer:

- the files written;
- the path of the image with the regions, for the review, and each area
  without one;
- the open findings, each with the unit expected to resolve it;
- the findings of `ingest-coverage` that are left, and why each is right;
- every `<!-- note -->` from the transcriptions without a `fix`, and what you
  need decided about it;
- everything that stayed prose because the format has no field for it;
- any `:::read-aloud` block you could not place.

The maintainer decides what the book leaves open. Do not decide it yourself.

**Never**:

- write outside `adventures/<adventure-id>/package/` of the content repository,
  except for a decided `fix`;
- copy text of the book into the public repository, an issue, a commit
  message there, or anywhere outside the content repository. That includes
  describing a schema gap: write that up in original words with an invented
  example, or leave it to the maintainer;
- change a transcription, except to add a `<!-- fix: … -->` the maintainer has
  decided. If you find an error in one, report it. The correction goes through
  proofreading.
