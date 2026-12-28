"""Deterministic tools of the ingest pipeline (ADR-0008, docs/ingest/README.md).

Five commands, none of which calls a language model:

- ``ingest-crop`` cuts a page image into its columns or into a box;
- ``ingest-recognise`` reads a page with local text recognition (macOS only);
- ``ingest-compare`` lists where a transcription and a recognition disagree;
- ``ingest-coverage`` lists what of the pages is missing in the package, and
  what of the package is on no page;
- ``ingest-regions`` draws the areas' regions, or a grid of fractions, on a map.

``transcription`` reads a page, for the structuring session to copy prose with.

No command writes into a repository: scans, crops and recognition output are
not committed (ADR-0008).
"""
