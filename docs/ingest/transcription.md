# The transcription convention

A transcription is the corrected text layer of the ingest pipeline
([ADR-0008](../adr/0008-ingest-pipeline.md)). It holds the text of one book
page as printed, together with what the page's typography means. Every later
step reads it instead of the page image. It is Markdown, so a human can
proofread it against the page in prose.

The procedure that writes it is in [README.md](README.md). A complete page in
this convention is in [the example](example/README.md).

## Files

- One file per book page:
  `adventures/<adventure-id>/sources/pages/<page>.md` in the content repository.
- `<adventure-id>` is the package's id, the same as the manifest's `id` and the
  name of the adventure's directory, which holds the package in `package/`
  beside `sources/`.
- `<page>` is the page number **printed in the book**, zero-padded to three
  digits: `004.md`, `016.md`, `112.md`. Where the scan's file number differs
  from the printed number, the procedure converts it. The file name is always
  the book's number, so that `source.pages` in the package and the file
  agree.
- A page without text, such as a full-page map or illustration, still gets a
  file with only its `<!-- image: … -->` line. Every page of a unit then has a
  file, and a missing file means a page has not been transcribed yet.
- The file is UTF-8 and ends with a newline.

## What a transcription keeps, and what it drops

It keeps **the text as printed**:

- in the book's language, untranslated;
- with the book's spelling, including its misprints, and with area labels as
  the text prints them, even where the map prints them differently;
- with emphasis, lists and tables as printed.

Fixing the book is a decision, not a transcription. The transcription records
that something looks wrong, with a `<!-- note: … -->` (below). A human decides
what is meant. A decided misprint is recorded as a `<!-- fix: … -->` beside the
printed text, and any other decision in the package, in a field or in
`gm_notes`. A transcription that has been corrected silently can no longer be
checked against the page.

It drops what belongs to the page, not to the text:

- running heads, page numbers and footers;
- hyphenation at a line end: `scur-` and `ries` on the next line become
  `scurries`. A hyphen that belongs to the word stays: `half-empty`.
- the line breaks of the print. A paragraph is one line in the file, and
  paragraphs are separated by a blank line.

## Reading order

Two-column pages are read down the left column, then down the right. A box or
sidebar goes where it interrupts the flow of the text. A box spanning both
columns goes where the text above it ends. When a sentence runs on from one
column to the next, it is one sentence in the file.

## Markup

### Headings

Headings keep their printed level, starting at `##`. `#` is not used, because
the file is one page and not a document of its own.

```markdown
## The Old Mill

### A3. Grain Store
```

An area heading keeps its label exactly as printed, including the
punctuation after it. The structuring step reads the label from it.

### Read-aloud text

Text the book gives to read to the players is a fenced block. In most books it
is shaded or boxed, or set in another typeface:

```markdown
:::read-aloud
Sacks of grain, gnawed open. Something scurries behind them.
:::
```

This is the one place where visibility is decided. Only text inside
`:::read-aloud` can become text the table hears. A box is marked as read-aloud
**because the page sets it so**, never because its content sounds like it.

A sentence that says when to read the block, such as "If the characters
search the sacks, read:", stays outside the block, where the book prints it.
The structuring step turns it into the block's `when`, or into a secret's
`on_discovery`.

### Sidebars

A framed box meant for the dungeon master only — advice, variant rules,
background — is a fenced block of its own. Its printed title, if it has one,
is its first line, in bold:

```markdown
:::sidebar
**Running the Rats**

The rats are hungry, not brave.
:::
```

### Stat blocks

A creature's statistics, wherever they are printed, are a fenced block. Inside
it, the lines keep their printed order and labels:

```markdown
:::stat-block
**Mill Rat**

_Small beast, unaligned_

**Armour Class** 12
:::
```

### Handouts

Text the book prints to be copied or shown to the players — a letter, a
notice, an inscription — is a fenced block:

```markdown
:::handout
WANTED: someone brave enough to look in on the mill.
:::
```

### Emphasis, lists, tables

- **Bold** as printed: `**mill rats**`. In running text a bold name usually
  points at a stat block. The structuring step uses it to find the reference.
- _Italic_ as printed: `_lantern of truth_`. Spells and magic items are
  usually set this way.
- Lists as printed, with `-` for bullets and `1.` for numbered lists.
- Tables as Markdown tables, with the header row as printed. A dice column
  keeps its printed ranges: `| 1–2 |`.

### Images

An image, a map or an illustration on the page is one comment line, where it
stands, describing what it shows. It does not describe what it says.

```markdown
<!-- image: map of the mill, two floors and a cellar, areas A1–A5 -->
```

The image itself is cut from the scan as an asset by the structuring step. It
is not part of the transcription.

### Comments for the proofreader

HTML comments do not render. They carry what the human must see, and they are
removed or kept as the procedure says:

| Comment | Means | Lifetime |
| --- | --- | --- |
| `<!-- unsure: … -->` | Right after a word or passage that could not be read with certainty, saying what is unclear: `sacks<!-- unsure: sacks or socks -->`. | Resolved during proofreading against the page, then removed. A committed transcription has none. |
| `<!-- note: … -->` | Something on the page looks wrong or inconsistent: a label the map prints differently, a word that seems missing. The text around it stays as printed. | Kept. The structuring step reads it and asks the maintainer. |
| `<!-- fix: … -> … -->` | Right after a misprint: what the maintainer decided it should say ([below](#decided-fixes)). | Kept. The structuring step and `ingest-coverage` read the corrected text. |
| `<!-- continues -->` | Last line of a page whose last sentence or block runs on to the next page. | Kept. |
| `<!-- continued -->` | First line of a page that continues one. | Kept. |
| `<!-- image: … -->` | An image on the page (above). | Kept. |

No other comments are used. A comment never carries text of the book that is
not also in the file as text; a fix adds only the correction.

### Decided fixes

A misprint stays in the text as printed. What the maintainer decided about it
stands right after it, as the printed text, an arrow and the corrected text:

```markdown
Sacks of grains<!-- fix: grains -> grain -->, gnawed open.
```

- The printed text in the comment is exactly what stands before it, markup
  included. A `note` about the same place may stand between the two.
- It may be more than one word. For a missing word, name the word before it:
  `sacks grain<!-- fix: sacks grain -> sacks of grain -->`.
- Only a decision of the maintainer is a fix. What merely looks wrong is a
  `note`.

The correction is made once and survives every later run of the structuring
step (ADR-0008). `ingest-coverage` reports a fix whose printed text does not
stand right before it.
