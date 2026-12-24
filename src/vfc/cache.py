"""On-disk JSON cache for transcripts, searches, and pages."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from vfc.display import show_message, show_path


class DiskCache:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._write_failed = False

    def _path(self, namespace: str, key: str) -> Path:
        # surrogatepass: a key may hold a lone surrogate, as a claim does
        # when the model's reply splits an emoji ("\ud83d"), or a file path
        # with bytes that are not UTF-8. Plain UTF-8 refused it with
        # UnicodeEncodeError, a traceback after the paid calls. Every other
        # key hashes to the same name as before.
        digest = hashlib.sha256(
            f"{namespace}\n{key}".encode("utf-8", "surrogatepass")
        ).hexdigest()
        folder = self.root / namespace
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"{digest}.json"

    def get(self, namespace: str, key: str) -> Any | None:
        try:
            path = self._path(namespace, key)
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            return None

    def set(self, namespace: str, key: str, value: Any, warn: bool = True) -> None:
        """Keep value, or warn once on stderr when the cache cannot be written.

        A full disk or a cache folder that turned read-only must not end
        the run: the transcript or reply was already paid for, and the
        reports can still be written from it. With warn=False a failed
        write is passed over without a word, for a copy that only saves time.
        """
        try:
            self._set(namespace, key, value)
        except OSError as exc:
            if warn and not self._write_failed:
                self._write_failed = True
                reason = exc.strerror or str(exc)
                print(
                    show_message(
                        f"Could not write to cache folder {show_path(self.root)}: {reason}. "
                        "The run goes on, but a rerun will pay again for what is not cached."
                    ),
                    file=sys.stderr,
                )

    def _set(self, namespace: str, key: str, value: Any) -> None:
        path = self._path(namespace, key)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(value, handle)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def has(self, namespace: str, key: str) -> bool:
        return self.get(namespace, key) is not None
