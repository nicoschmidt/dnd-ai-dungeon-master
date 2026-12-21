"""Export the journal's records as JSON Schema, for the game master view's generated types.

    python -m dungeon_master.journal.schema [output path]

Writes `client/src/contract/journal-records.schema.json` by default. The client
turns it into TypeScript with `npm run contract`. Both files are committed;
tests/test_journal.py fails when the schema is stale, and CI fails when the
TypeScript is.
"""

import json
import sys
from pathlib import Path

from pydantic import TypeAdapter

from ..events.schema import without_field_titles
from .records import JOURNAL_VERSION, JournalRecord

DEFAULT_OUTPUT = (
    Path(__file__).resolve().parents[3]
    / "client"
    / "src"
    / "contract"
    / "journal-records.schema.json"
)


def journal_schema() -> dict:
    """The records as one JSON Schema document, in serialisation mode like the table's."""
    refs, schema = TypeAdapter.json_schemas(
        [("record", "serialization", TypeAdapter(JournalRecord))],
        ref_template="#/$defs/{model}",
    )
    defs = without_field_titles(schema["$defs"])
    defs["JournalRecord"] = {"title": "JournalRecord", **refs[("record", "serialization")]}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "JournalContract",
        "description": (
            f"The session journal's records, version {JOURNAL_VERSION}. Generated from "
            "dungeon_master.journal.records by `python -m dungeon_master.journal.schema`; "
            "do not edit by hand."
        ),
        "type": "object",
        "properties": {
            "journal_version": {"const": JOURNAL_VERSION},
            "record": {"$ref": "#/$defs/JournalRecord"},
        },
        "required": ["journal_version", "record"],
        "additionalProperties": False,
        "$defs": dict(sorted(defs.items())),
    }


def render() -> str:
    return json.dumps(journal_schema(), indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> None:
    output = Path(argv[1]) if len(argv) > 1 else DEFAULT_OUTPUT
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render())
    print(f"wrote {output}")


if __name__ == "__main__":
    main(sys.argv)
