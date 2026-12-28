# Example: one page through the pipeline

This example follows one page of **The Old Mill** through the ingest pipeline.
The Old Mill is the example adventure written for this project; every word of
it is original ([PROVENANCE](../../../tests/fixtures/PROVENANCE.md)). It was
never printed, so there is no scan. The example starts at the transcription
and shows what the page becomes in the package. A real page starts one step
earlier, at its image ([README.md](../README.md), step 2).

## The transcription

[`adventures/the-old-mill/sources/pages/004.md`](adventures/the-old-mill/sources/pages/004.md)
is book page 4, transcribed in [the convention](../transcription.md). It holds
areas A2 and A3 of the mill. It is laid out as in the content repository,
where the package would sit beside it in `adventures/the-old-mill/package/`;
here the package is the test fixture.

## What it becomes

The page becomes two areas of
[`locations/old-mill.json`](../../../tests/fixtures/the-old-mill/locations/old-mill.json)
in the example package. Part by part:

| On the page | In the package |
| --- | --- |
| `### A2. Mill room` | area `a2`, `label` `"A2"`, `name` `"Mill room"` |
| the first `:::read-aloud` under A2 | `a2` `read_aloud[0]`, id `enter`, `text` word for word |
| "The gears are jammed …" | `a2` `gm_notes` |
| "A door leads out to the yard (A1), another to the grain store (A3). A ladder climbs to the loft (A4)." | `a2` `connections`: `a1` and `a3` via `door`, `a4` via `ladder` |
| `<!-- image: a jammed gear wheel … -->` | nothing: an illustration that shows no map and no handout is not an asset |
| `### A3. Grain store` | area `a3` |
| the first `:::read-aloud` under A3 | `a3` `read_aloud[0]`, id `enter` |
| "Rats everywhere. The trapdoor lies under the sacks." | `a3` `gm_notes` |
| "A door leads back to the mill room (A2)." | `a3` `connections`: `a2` via `door` |
| **Rats.** "… 1d4 + 1 **mill rats** attack …" | encounter `rats`: `trigger` "When anyone moves the sacks.", opponent `mill-rat` (the bold name points at its stat block, `monsters/mill-rat.json`), `count` `"1d4+1"` |
| "If the party has three characters or fewer, there are only two." | the encounter's `scaling`: `party_size` `max` 3, two `mill-rat` |
| `:::sidebar` **Running the Rats** | the encounter's `gm_notes`. A sidebar is for the dungeon master and never becomes read-aloud text |
| **Trapdoor.** "A trapdoor down to the cellar (A5) …" | secret `trapdoor`: `gm_notes`, `check` Wisdom (Perception) DC 13 |
| "Then read:" and the `:::read-aloud` after it | the secret's `on_discovery`, id `found`. The sentence before the block decides where it goes: read on discovering the secret, not on entering the area |
| the trapdoor's way down to A5 | `a3` `connections`: `a5` via `trapdoor`, with `secret` `trapdoor`, so the party does not know it until it is found |
| **Treasure.** | `a3` `treasure` |

Three things the example shows that hold for every page:

- **Visibility comes from the markup.** Three blocks on this page reach the
  table, and they are exactly the three `:::read-aloud` blocks. Everything
  else, the sidebar included, is for the dungeon master.
- **One sentence can become structure.** "A door leads … another … a ladder
  …" is three connections. A condition before a read-aloud block moves the
  block. A number for small parties is `scaling`. A sentence that fits no
  field stays prose in `gm_notes`.
- **Ids are the structuring step's to choose.** The page prints neither `enter`
  nor `found`. They follow the package's rules for ids
  ([adventure-package.md](../../adventure-package.md#ids-and-references)) and
  stay stable once committed.

Comparing the page with the package,
`ingest-coverage adventures/the-old-mill --pages 4`, reports eight sentences
missing: those that became connections, a check, a trigger or scaling, and "Then
read:". It reports three on no page, which the structuring step wrote itself.
`tests/test_ingest_coverage.py` holds that output. None of it is a mistake, and
a finding outside these kinds would be one to look at.

`tests/test_ingest_example.py` checks that this page and the package agree:
every read-aloud block on the page is a read-aloud text of the location, and
every area heading names an area with that label and name.
