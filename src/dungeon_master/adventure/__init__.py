"""Adventure content, reached through a port and never through a path (ADR-0003).

The models of the v1 adventure package (`models`, the source of the JSON
Schema under `schemas/adventure/v1/`), the loader and package checks behind
`validate-adventure` (`package`, `validate`), the `AdventureRepository` port,
and an in-memory implementation. Imports neither a web framework nor the
Claude Agent SDK. Real adventure content never lives here: only original or
SRD material, under `fixtures/`, with its provenance.
"""
