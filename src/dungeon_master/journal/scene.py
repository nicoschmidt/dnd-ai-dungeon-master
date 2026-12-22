"""The `scene_started` record's fields, from the location a session plays."""

from typing import Any

from ..adventure.models import Area, Location, ReadAloud, Secret
from ..adventure.paths import secret_path


def scene_started(location: Location) -> dict[str, Any]:
    """Every read-aloud block, secret and secret connection of the location, and no other's."""
    return {
        "location": location.id,
        "name": location.name,
        "arrival": _blocks(location.id, location.arrival.read_aloud if location.arrival else ()),
        "areas": [_area(location.id, area) for area in location.areas],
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
    }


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
