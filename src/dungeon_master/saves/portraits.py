"""The portraits players give their characters: image files in one directory (ADR-0010).

A file is named after a hash of its content, which is the portrait's id. So the
same image is one file, and an id never changes what it shows. Nothing is ever
deleted here: a saved game or a party file may still name it.
"""

import hashlib
import os
from pathlib import Path

LARGEST = 10 * 1024 * 1024
"""In bytes. The party form checks the same limit before it sends an image."""


class NotAnImage(Exception):
    """The content is none of the kinds of image a portrait can be."""


def _suffix(image: bytes) -> str:
    """The kind of image, told by its first bytes and not by what it is called."""
    if image.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if image.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if image.startswith(b"RIFF") and image[8:12] == b"WEBP":
        return ".webp"
    raise NotAnImage()


class Portraits:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def keep(self, image: bytes) -> str:
        """Store the image and return its id. Raises `NotAnImage`."""
        suffix = _suffix(image)
        id = hashlib.sha256(image).hexdigest()[:32]
        self._directory.mkdir(parents=True, exist_ok=True)
        beside = self._directory / f"{id}.tmp"
        beside.write_bytes(image)
        os.replace(beside, self._directory / f"{id}{suffix}")
        return id

    def file(self, id: str) -> Path | None:
        """The image's file. `id` has the shape of one, which the caller has checked."""
        found = (self._directory / f"{id}{suffix}" for suffix in (".png", ".jpg", ".webp"))
        return next((path for path in found if path.is_file()), None)
