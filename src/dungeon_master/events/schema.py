"""Export the table's contract as JSON Schema, for the client's generated types.

    python -m dungeon_master.events.schema [output path]

Writes `client/src/contract/table-events.schema.json` by default. The client
turns it into TypeScript with `npm run contract`. Both files are committed;
tests/test_event_contract.py fails when the schema is stale, and CI fails when
the TypeScript is.
"""

import json
import sys
from pathlib import Path

from pydantic import TypeAdapter

from .contract import (
    CONTRACT_VERSION,
    DeclaredAction,
    GamePlayed,
    PartyEntry,
    SessionResume,
    SessionSave,
    SessionStart,
    StartScreen,
    TableEvent,
)

DEFAULT_OUTPUT = (
    Path(__file__).resolve().parents[3] / "client" / "src" / "contract" / "table-events.schema.json"
)


def without_field_titles(defs: dict) -> dict:
    """The definitions without their fields' titles.

    A field's title would become a TypeScript alias of its own (`Type1`,
    `TurnId3`); without it the field's type is written inline.
    """
    for definition in defs.values():
        for field in definition.get("properties", {}).values():
            field.pop("title", None)
    return defs


def contract_schema() -> dict:
    """The contract as one JSON Schema document.

    Serialisation mode throughout: a field with a default is always present on
    the wire, so the TypeScript types must not mark it optional.
    """
    refs, schema = TypeAdapter.json_schemas(
        [
            ("event", "serialization", TypeAdapter(TableEvent)),
            ("action", "serialization", TypeAdapter(DeclaredAction)),
            ("party", "serialization", TypeAdapter(PartyEntry)),
            ("start_screen", "serialization", TypeAdapter(StartScreen)),
            ("session_start", "serialization", TypeAdapter(SessionStart)),
            ("session_resume", "serialization", TypeAdapter(SessionResume)),
            ("session_save", "serialization", TypeAdapter(SessionSave)),
            ("game_played", "serialization", TypeAdapter(GamePlayed)),
        ],
        ref_template="#/$defs/{model}",
    )
    defs = without_field_titles(schema["$defs"])
    defs["TableEvent"] = {"title": "TableEvent", **refs[("event", "serialization")]}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "TableContract",
        "description": (
            f"The table's event contract, version {CONTRACT_VERSION}. Generated from "
            "dungeon_master.events.contract by `python -m dungeon_master.events.schema`; "
            "do not edit by hand."
        ),
        "type": "object",
        "properties": {
            "contract_version": {"const": CONTRACT_VERSION},
            "event": {"$ref": "#/$defs/TableEvent"},
            "action": refs[("action", "serialization")],
            "party_entry": refs[("party", "serialization")],
            "start_screen": refs[("start_screen", "serialization")],
            "session_start": refs[("session_start", "serialization")],
            "session_resume": refs[("session_resume", "serialization")],
            "session_save": refs[("session_save", "serialization")],
            "game_played": refs[("game_played", "serialization")],
        },
        "required": [
            "contract_version",
            "event",
            "action",
            "party_entry",
            "start_screen",
            "session_start",
            "session_resume",
            "session_save",
            "game_played",
        ],
        "additionalProperties": False,
        "$defs": dict(sorted(defs.items())),
    }


def render() -> str:
    return json.dumps(contract_schema(), indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> None:
    output = Path(argv[1]) if len(argv) > 1 else DEFAULT_OUTPUT
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render())
    print(f"wrote {output}")


if __name__ == "__main__":
    main(sys.argv)
