"""The characters' portraits: an image in, and out again by its id (ADR-0010).

They belong to no session: the party form sends them before there is one.
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..saves.portraits import LARGEST, NotAnImage, Portraits
from ..session.party import PORTRAIT_ID

router = APIRouter(prefix="/api/portraits")


class Portrait(BaseModel):
    id: str


def _portraits(request: Request) -> Portraits:
    return request.app.state.portraits


@router.post("", status_code=status.HTTP_201_CREATED)
async def keep(request: Request) -> Portrait:
    """Store the image that is the request's body. Its content says what it is."""
    image = bytearray()
    async for chunk in request.stream():
        image += chunk
        if len(image) > LARGEST:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The image is too large.")
    try:
        return Portrait(id=_portraits(request).keep(bytes(image)))
    except NotAnImage:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "A portrait is a PNG, a JPEG or a WebP."
        ) from None


@router.get("/{id}")
def show(request: Request, id: Annotated[str, Path(pattern=PORTRAIT_ID)]) -> FileResponse:
    file = _portraits(request).file(id)
    if file is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such portrait.")
    return FileResponse(file)
