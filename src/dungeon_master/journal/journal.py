"""The session journal itself: records appended in order, to memory and to a file."""

from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar

from ..events.log import EventLog
from .records import Record

R = TypeVar("R", bound=Record)


def utc_now() -> datetime:
    return datetime.now(UTC)


def journal_file(directory: Path, session_id: str, started: datetime) -> Path:
    """Where a session's journal goes: one file per session, sorted by when it started."""
    return directory / f"{started:%Y%m%dT%H%M%SZ}-{session_id}.journal.jsonl"


class Journal:
    """Append-only: a record, once written, is never changed or removed.

    Every record is kept in memory, where the game master's stream reads it,
    with the id `<session id>:<seq>`, and, given a `path`, appended to that
    file as one JSON line and flushed at once, so a crash loses nothing that
    was written. `redact` is applied to every line
    before it reaches the file, as a last defence: no record is built from a
    credential in the first place.
    """

    def __init__(
        self,
        session_id: str,
        path: Path | None = None,
        *,
        clock: Callable[[], datetime] = utc_now,
        redact: Callable[[str], str] = lambda text: text,
    ) -> None:
        self.session_id = session_id
        self.path = path
        self._clock = clock
        self._redact = redact
        self._log = EventLog[Record](session_id)
        self._file = None
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._file = path.open("a", encoding="utf-8")

    @property
    def records(self) -> tuple[Record, ...]:
        return self._log.events

    def write(self, kind: type[R], **fields: Any) -> R:
        """Append a record of `kind`; the header is filled in here."""
        record = kind(
            seq=len(self._log.events) + 1, at=self._clock(), session_id=self.session_id, **fields
        )
        self._log.publish(record)
        if self._file is not None:
            self._file.write(self._redact(record.model_dump_json()) + "\n")
            self._file.flush()
        return record

    def subscribe(self, last_event_id: str | None = None) -> AsyncIterator[tuple[str, Record]]:
        """Every record after `last_event_id`, then each new one; see `EventLog`."""
        return self._log.subscribe(last_event_id)

    def close(self) -> None:
        """End every subscription once it has caught up, and close the file."""
        self._log.close()
        if self._file is not None:
            self._file.close()
            self._file = None
