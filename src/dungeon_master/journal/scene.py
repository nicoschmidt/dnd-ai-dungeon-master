"""The fields of the `scene_started` and `quest_started` records, from the adventure."""

from typing import Any

from ..adventure.models import Area, Encounter, Location, Quest, ReadAloud, Secret
from ..adventure.paths import secret_path


def scene_started(location: Location) -> dict[str, Any]:
    """Every block, secret, secret connection and encounter of the location, and no other's."""
    return {
        "location": location.id,
        "name": location.name,
        "arrival": _blocks(location.id, location.arrival.read_aloud if location.arrival else ()),
        "areas": [_area(location.id, area) for area in location.areas],
        "on_the_way": _encounters(
            location.id, location.travel.encounters if location.travel else ()
        ),
        "leaving": _encounters(location.id, location.leaving_encounters),
    }


def quest_started(quest: Quest) -> dict[str, Any]:
    return {
        "quest": quest.id,
        "name": quest.name,
        "objective": list(quest.objective),
        "reward": list(quest.reward),
        "gm_notes": list(quest.gm_notes),
    }


def _area(base: str, area: Area) -> dict[str, Any]:
    path = f"{base}/{area.id}"
    return {
        "path": path,
        "label": area.label,
        "name": area.name,
        "read_aloud": _blocks(path, area.read_aloud),
        "secrets": [_secret(f"{path}/{secret.id}", secret) for secret in area.secrets],
        "connections": [
            {
                "to": connection.to if "/" in connection.to else f"{base}/{connection.to}",
                "via": connection.via,
                "direction": connection.direction,
                "secret": secret_path(base, area.id, connection.secret),
            }
            for connection in area.connections
            if connection.secret is not None
        ],
        "encounters": _encounters(path, area.encounters),
    }


def _encounters(prefix: str, encounters: tuple[Encounter, ...]) -> list[dict[str, Any]]:
    return [{"path": f"{prefix}/{e.id}", "trigger": list(e.trigger)} for e in encounters]


def _secret(path: str, secret: Secret) -> dict[str, Any]:
    return {
        "path": path,
        "gm_notes": list(secret.gm_notes),
        "check": secret.check.model_dump() if secret.check else None,
        "on_discovery": _blocks(path, secret.on_discovery),
    }


def _blocks(prefix: str, read_aloud: tuple[ReadAloud, ...]) -> list[dict[str, Any]]:
    return [
        {"path": f"{prefix}/{block.id}", "when": list(block.when), "text": list(block.text)}
        for block in read_aloud
    ]
