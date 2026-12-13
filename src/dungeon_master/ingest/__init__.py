"""Deterministic tools of the ingest pipeline (ADR-0008, docs/ingest/README.md).

Three commands, none of which calls a language model:

- ``ingest-crop`` cuts a page image into its columns or into a box;
- ``ingest-recognise`` reads a page with local text recognition (macOS only);
- ``ingest-compare`` lists where a transcription and a recognition disagree.

No command writes into a repository: scans, crops and recognition output are
not committed (ADR-0008).
"""
