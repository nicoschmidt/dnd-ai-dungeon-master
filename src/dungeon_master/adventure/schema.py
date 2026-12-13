"""Export the adventure package's models as JSON Schema, one file per entity kind.

    python -m dungeon_master.adventure.schema [output directory]

Writes `schemas/adventure/v1/` by default. The files are committed, so the
private content repository and the ingest pipeline can read them without the
engine; tests/test_adventure_package.py fails when they are stale. The models
in `models.py` are the source: never edit the files by hand.
"""

import json
import sys
from pathlib import Path

from pydantic import BaseModel

from .models import (
    SCHEMA_VERSION,
    AssetEntry,
    Handout,
    Item,
    Location,
    Manifest,
    Monster,
    Npc,
    Quest,
    RandomTable,
    Rule,
)

MAJOR = SCHEMA_VERSION.split(".")[0]
DEFAULT_OUTPUT = Path(__file__).resolve().parents[3] / "schemas" / "adventure" / f"v{MAJOR}"

# File name → (model, where its files live in a package).
SCHEMAS: dict[str, tuple[type[BaseModel], str]] = {
    "adventure": (Manifest, "adventure.json"),
    "location": (Location, "locations/<id>.json"),
    "quest": (Quest, "quests/<id>.json"),
    "npc": (Npc, "npcs/<id>.json"),
    "monster": (Monster, "monsters/<id>.json"),
    "item": (Item, "items/<id>.json"),
    "table": (RandomTable, "tables/<id>.json"),
    "rule": (Rule, "rules/<id>.json"),
    "handout": (Handout, "handouts/<id>.json"),
    "asset": (AssetEntry, "assets/<maps|portraits|art>/<id>.json"),
}


def entity_schema(name: str) -> dict:
    model, where = SCHEMAS[name]
    generated = model.model_json_schema(mode="validation")
    description = generated.pop("description", "")
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$comment": (
            f"Adventure package {SCHEMA_VERSION}, {where}. Generated from "
            "dungeon_master.adventure.models by `python -m dungeon_master.adventure.schema`; "
            "do not edit by hand. Specified in docs/adventure-package.md."
        ),
        **({"description": description} if description else {}),
        **generated,
    }


def render(name: str) -> str:
    return json.dumps(entity_schema(name), indent=2, ensure_ascii=False) + "\n"


def file_name(name: str) -> str:
    return f"{name}.schema.json"


def main(argv: list[str]) -> None:
    output = Path(argv[1]) if len(argv) > 1 else DEFAULT_OUTPUT
    output.mkdir(parents=True, exist_ok=True)
    for stale in output.glob("*.schema.json"):
        if stale.name not in {file_name(n) for n in SCHEMAS}:
            stale.unlink()
            print(f"removed {stale}")
    for name in SCHEMAS:
        (output / file_name(name)).write_text(render(name), encoding="utf-8")
    print(f"wrote {len(SCHEMAS)} schemas to {output}")


if __name__ == "__main__":
    main(sys.argv)
