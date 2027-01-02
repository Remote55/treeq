"""Short-lived storage for the segmented point cloud an analysis produced.

The pipeline can write a plot-wide PLY carrying the wood/leaf/ground label of
every point - the same labels the DBH, volume and carbon figures were taken
from. The viewer needs that file to show the separation it computed; without it
the browser keeps displaying the raw cloud it parsed on upload, and pressing
"analyse" appears to do nothing to the picture.

Payloads and expiry records share a temporary directory across workers. A
restart does not renew a file's lifetime. These are disposable artifacts, not
a permanent research archive; the entry cap can evict files earlier than TTL.
"""

from __future__ import annotations

import json
import math
import os
import re
import secrets
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

# ids are generated here and only ever compared against this shape, so a
# traversal attempt ("../../etc/passwd") can never reach the filesystem.
_ID_PATTERN = re.compile(r"\A[A-Za-z0-9_-]{16,64}\Z")

DEFAULT_TTL_SECONDS = 30 * 60
DEFAULT_MAX_ENTRIES = 32


@dataclass
class _Entry:
    path: Path
    created_at: float
    expires_at: float


class SegmentedCloudStore:
    """Keeps recently produced segmented clouds until they expire.

    Thread-safe: FastAPI runs the pipeline in a threadpool, so puts can overlap
    with a browser fetching an earlier one.
    """

    def __init__(
        self,
        *,
        root: Path | None = None,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        max_entries: int = DEFAULT_MAX_ENTRIES,
        clock: object = time.time,
    ) -> None:
        # A stable directory, not mkdtemp. uvicorn runs several workers - the
        # repo's own Dockerfile asks for two - and a random per-process root
        # meant the worker that answered the download was usually not the one
        # that wrote the file. The browser then got a 404 saying "expired",
        # which points at the TTL and not at the real cause.
        self._root = Path(root) if root else Path(tempfile.gettempdir()) / "treeq-segmented"
        self._root.mkdir(parents=True, exist_ok=True)
        self._ttl = float(ttl_seconds)
        self._max_entries = int(max_entries)
        if not math.isfinite(self._ttl) or self._ttl <= 0:
            raise ValueError("ttl_seconds must be positive and finite")
        if self._max_entries < 1:
            raise ValueError("max_entries must be positive")
        self._clock = clock
        self._entries: dict[str, _Entry] = {}
        self._lock = threading.Lock()

    @property
    def root(self) -> Path:
        return self._root

    def put(self, data: bytes) -> str:
        """Store a PLY and return its id."""
        cloud_id, path = self.reserve()
        with path.open("xb") as payload:
            payload.write(data)
        self.commit(cloud_id, path)
        return cloud_id

    def reserve(self) -> tuple[str, Path]:
        """Reserve an id and a scratch path for the pipeline to write to.

        Saves reading a multi-megabyte file into memory only to write it back
        out. The path ends in `.part`: `get` serves only the final name, so a
        download can never catch a file mid-write. The caller must call `commit`.
        """
        cloud_id = secrets.token_urlsafe(24)
        return cloud_id, self._root / f"{cloud_id}.ply.part"

    def commit(self, cloud_id: str, path: Path) -> str | None:
        """Publish a reserved id, or return None if the file was never written.

        Publish the expiry record before the final payload name. Readers may
        briefly see a record without bytes, but never serve untracked bytes.
        The final rename is atomic on the same filesystem.
        """
        if not _ID_PATTERN.fullmatch(cloud_id or ""):
            raise ValueError("Invalid reserved cloud id")
        expected = self._root / f"{cloud_id}.ply.part"
        if path.resolve() != expected.resolve() or path.is_symlink():
            raise ValueError("commit requires the reserved scratch path")
        if not path.exists() or path.stat().st_size == 0:
            self._remove_file(path)
            return None
        final = self._root / f"{cloud_id}.ply"
        with self._lock:
            created_at = self._now()
            expires_at = created_at + self._ttl
            if not math.isfinite(created_at) or not math.isfinite(expires_at):
                raise ValueError("Store clock must return a finite timestamp")
            metadata = self._root / f"{cloud_id}.json"
            pending_metadata = self._root / f"{cloud_id}.json.part"
            try:
                with pending_metadata.open("x", encoding="ascii") as record:
                    json.dump({
                        "version": 1,
                        "created_at": created_at,
                        "expires_at": expires_at,
                    }, record, allow_nan=False)
                os.replace(pending_metadata, metadata)
                os.replace(path, final)
            except OSError:
                self._remove_file(pending_metadata)
                self._remove_file(metadata)
                raise
            self._evict_locked()
        return cloud_id

    def get(self, cloud_id: str) -> bytes | None:
        """Return the stored PLY, or None if unknown, expired or malformed.

        Every read uses the persisted expiry, including another worker's files.
        Legacy files without records fail closed; their age cannot be proven.
        Shared filesystem access is required across workers, and TTL assumes
        a functioning wall clock. This is not a distributed quota service.
        """
        if not _ID_PATTERN.match(cloud_id or ""):
            return None
        with self._lock:
            self._evict_locked()
            entry = self._entries.get(cloud_id)
            if entry is None or entry.path.is_symlink():
                return None
            path = entry.path
        try:
            data = path.read_bytes()
        except OSError:
            with self._lock:
                self._entries.pop(cloud_id, None)
            return None
        # Zero bytes is not a cloud. commit() never publishes an empty file, so
        # this only catches something that went wrong outside the store.
        return data or None

    def _now(self) -> float:
        clock = self._clock
        return float(clock())  # type: ignore[operator]

    def _evict_locked(self) -> None:
        """Reconcile disk records, expire files and enforce the local entry cap.

        The scan includes other workers' completed publications. Concurrent
        writers are not serialized between processes, so the cap is reconciled
        on operations rather than claimed as a global admission reservation.
        """
        now = self._now()
        self._entries.clear()
        for metadata in self._root.glob("*.json"):
            cloud_id = metadata.stem
            if not _ID_PATTERN.fullmatch(cloud_id):
                continue
            entry = self._read_entry(cloud_id, metadata)
            if entry is None:
                self._discard_locked(cloud_id, _Entry(self._root / f"{cloud_id}.ply", 0, 0))
            elif now >= entry.expires_at:
                self._discard_locked(cloud_id, entry)
            else:
                self._entries[cloud_id] = entry

        # New publishers create metadata first. A final PLY without a record
        # therefore belongs to the old format or an interrupted/corrupt write.
        for path in self._root.glob("*.ply"):
            cloud_id = path.stem
            if _ID_PATTERN.fullmatch(cloud_id) and not (self._root / f"{cloud_id}.json").exists():
                self._remove_file(path)

        overflow = len(self._entries) - self._max_entries
        if overflow > 0:
            oldest = sorted(self._entries.items(), key=lambda kv: kv[1].created_at)
            for cloud_id, entry in oldest[:overflow]:
                self._discard_locked(cloud_id, entry)

    def _read_entry(self, cloud_id: str, metadata: Path) -> _Entry | None:
        try:
            if metadata.is_symlink():
                return None
            with metadata.open("r", encoding="ascii") as record:
                text = record.read(1025)
            if len(text) > 1024:
                return None
            values = json.loads(text)
            if not isinstance(values, dict) or values.get("version") != 1:
                return None
            created_at, expires_at = values["created_at"], values["expires_at"]
            if type(created_at) not in (int, float) or type(expires_at) not in (int, float):
                return None
            if not math.isfinite(created_at) or not math.isfinite(expires_at) or expires_at <= created_at:
                return None
            return _Entry(self._root / f"{cloud_id}.ply", created_at, expires_at)
        except (OSError, ValueError, KeyError, UnicodeError, OverflowError):
            return None

    def _discard_locked(self, cloud_id: str, entry: _Entry) -> None:
        self._entries.pop(cloud_id, None)
        self._remove_file(entry.path)
        self._remove_file(self._root / f"{cloud_id}.json")

    @staticmethod
    def _remove_file(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            # A different worker may still hold a Windows file handle. The
            # record is refused now; later operations retry physical cleanup.
            # One locked expired file must not break unrelated valid reads.
            pass


# One store per process. The analyse endpoint writes into it and the download
# endpoint reads from it; both live in the same worker.
store = SegmentedCloudStore()
