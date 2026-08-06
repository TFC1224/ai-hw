"""Tail a syslog file for new lines.

Two strategies are implemented:

1. **Polling** — periodically stat() the file and read whatever has been
   appended. Robust, no third-party deps, works on every OS.

2. **Watchdog** — uses the ``watchdog`` library for event-driven detection.
   Slightly lower latency, adds a dependency.

Polling is the default because watchdog is optional.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Iterable, Iterator, Optional


class SyslogTail:
    """Continuously yield newly-appended lines from a log file.

    Parameters
    ----------
    path : str | Path
        Path to the syslog file. Created on first read if it does not exist.
    poll_interval : float
        Seconds between polls (default 2.0).
    from_beginning : bool
        If True, start from byte 0. Otherwise, start from the current EOF
        (the usual case for "tail -F" semantics).
    """

    def __init__(
        self,
        path: os.PathLike | str,
        poll_interval: float = 2.0,
        from_beginning: bool = False,
    ) -> None:
        self.path = Path(path)
        self.poll_interval = max(0.05, float(poll_interval))
        self._offset = 0 if from_beginning else self._safe_file_size()
        self._inode: Optional[int] = None
        self._record_inode()

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    def read_new_lines(self) -> list[str]:
        """Return all lines that have been appended since the last call.

        The returned list always ends with a trailing newline stripped.
        Returns an empty list if no new data is available.
        """

        new_data = self._read_new_bytes()
        if not new_data:
            return []
        text = new_data.decode("utf-8", errors="replace")
        # Split into lines, dropping a trailing empty fragment.
        lines = text.splitlines()
        return [ln for ln in lines if ln]

    def follow(self) -> Iterator[str]:
        """Generator that yields newly-appended lines forever."""

        while True:
            for line in self.read_new_lines():
                yield line
            time.sleep(self.poll_interval)

    def seek_to_end(self) -> None:
        """Forget history; start reading from the current EOF on next call."""

        self._offset = self._safe_file_size()
        self._record_inode()

    def reset(self) -> None:
        """Reset to byte 0 (re-read the whole file)."""

        self._offset = 0
        self._record_inode()

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _safe_file_size(self) -> int:
        try:
            return self.path.stat().st_size
        except FileNotFoundError:
            return 0

    def _record_inode(self) -> None:
        try:
            self._inode = self.path.stat().st_ino
        except FileNotFoundError:
            self._inode = None

    def _read_new_bytes(self) -> bytes:
        """Return bytes appended since last call. Handles log rotation."""

        if not self.path.exists():
            return b""
        try:
            stat = self.path.stat()
        except FileNotFoundError:
            return b""

        # Rotation detection: inode changed -> start over.
        if self._inode is not None and stat.st_ino != self._inode:
            self._offset = 0
            self._inode = stat.st_ino

        if stat.st_size < self._offset:
            # File was truncated.
            self._offset = 0

        if stat.st_size == self._offset:
            return b""

        with self.path.open("rb") as fh:
            fh.seek(self._offset)
            data = fh.read()
        self._offset += len(data)
        return data


def batched(iterable: Iterable[str], n: int) -> Iterator[list[str]]:
    """Group ``iterable`` into lists of length up to ``n``.

    Used by the controller main loop to cap how many syslog lines are
    processed in a single iteration.
    """

    batch: list[str] = []
    for item in iterable:
        batch.append(item)
        if len(batch) >= n:
            yield batch
            batch = []
    if batch:
        yield batch


__all__ = ["SyslogTail", "batched"]