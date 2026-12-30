"""Images the tests generate: none is ever kept in the repository."""

import json
import struct
import zlib
from pathlib import Path


def png(grey: int = 128) -> bytes:
    """One grey pixel."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        checked = kind + data
        return struct.pack(">I", len(data)) + checked + struct.pack(">I", zlib.crc32(checked))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    pixel = zlib.compress(bytes([0, grey]))
    chunks = chunk(b"IHDR", header) + chunk(b"IDAT", pixel) + chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + chunks


def give_a_portrait(package: Path, whose: str, visibility: str = "players") -> str:
    """A portrait for `whose` file, such as `npcs/miller-tobin`. Returns its id."""
    file = package / f"{whose}.json"
    portrait = f"{file.stem}-portrait"
    directory = package / "assets" / "portraits"
    directory.mkdir(exist_ok=True)
    (directory / f"{portrait}.png").write_bytes(png())
    entry = {
        "id": portrait,
        "file": f"{portrait}.png",
        "kind": "portrait",
        "visibility": visibility,
        "caption": None,
    }
    (directory / f"{portrait}.json").write_text(json.dumps(entry))
    file.write_text(json.dumps({**json.loads(file.read_text()), "portrait": portrait}))
    return portrait
