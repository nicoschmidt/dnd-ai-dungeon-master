# Prompt: transcribe a page

For a Claude Code session in the content repository, step 2 of the
[procedure](../README.md). The maintainer starts it with the adventure id, the
book page, and the path of the page's scan, for example:

> Transcribe book page 4 of `the-old-mill` from `../scans/scan-006.jpg`,
> following `../dnd-ai-dungeon-master/docs/ingest/prompts/transcribe.md`.

---

You are transcribing one page of a printed adventure into the project's
transcription convention. The transcription is the text layer every later
step reads. A human proofreads it against the page, so it has to be right as
printed, not improved.

**Read first**, before you look at the page:
`../dnd-ai-dungeon-master/docs/ingest/transcription.md` (the convention) and
`../dnd-ai-dungeon-master/docs/ingest/example/adventures/the-old-mill/sources/pages/004.md`
(a page in it).

**Then:**

1. Read the page image. Work out its layout before you write: columns, boxes,
   sidebars, stat blocks, tables, images, and the reading order of the
   convention.
2. Decide for every box what the page sets it as: read-aloud, sidebar, stat
   block, handout. The typography decides this, never the content: a shade, a
   frame, a typeface. If the page does not make it clear, mark the box
   `<!-- unsure: read-aloud or sidebar? -->` and leave it to the maintainer.
   Only text the page sets as read-aloud may be marked `:::read-aloud`.
3. Where a passage is hard to read — near the binding, small print, a dark
   box — read a crop of it (`ingest-crop`, into a temporary folder, never
   into a repository) before you write that passage.
4. Write the page to `adventures/<adventure-id>/sources/pages/<page>.md`,
   with `<page>` the printed page number, zero-padded to three digits.
5. Transcribe as printed:
   - in the book's language, untranslated;
   - misprints and inconsistent labels as printed, each inconsistency with a
     `<!-- note: … -->` beside it;
   - nothing added, nothing summarised, nothing left out except running heads,
     page numbers and footers.
   Join words hyphenated at a line end. Keep the paragraphs and drop the line
   breaks.
6. Where you cannot read a word with certainty, write your best reading and
   put `<!-- unsure: … -->` right after it, saying what the alternatives are.
   Do not guess silently.
7. If the page continues a sentence or block from the previous page, or runs
   on to the next, mark it with `<!-- continued -->` or `<!-- continues -->`.

**When done**, report to the maintainer:

- the file you wrote;
- the boxes you found, and what you marked each as;
- every `unsure` and every `note`, with its line.

Then run the cross-check (step 3 of the procedure) if the maintainer asks for
it.

**Never**:

- write anything outside `adventures/<adventure-id>/sources/` of the content
  repository;
- copy text of the page into the public repository, an issue, a commit
  message there, or anywhere outside the content repository;
- correct, translate or modernise the book's text;
- mark text as read-aloud because it sounds like it.
