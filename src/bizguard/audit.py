"""A JSONL audit sink with an optional tamper-evident hash chain.

Each line is one decision: timestamp, tool name, call id, action, reason code and
argument digest. It never carries argument or context values. With ``hash_chain``
enabled, every record links to the previous one so a single edited line fails
:func:`verify_chain`.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Union

from .canonical import CanonicalToolCall
from .decisions import Decision

log = logging.getLogger(__name__)

_GENESIS = "0" * 64


def _payload(record: dict[str, Any]) -> str:
    base = {key: value for key, value in record.items() if key != "hash"}
    return json.dumps(base, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash(prev_hash: str, record: dict[str, Any]) -> str:
    return hashlib.sha256((prev_hash + _payload(record)).encode("utf-8")).hexdigest()


def _last_hash(path: Path) -> str:
    if not path.exists():
        return _GENESIS
    last = ""
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                last = line
    if not last:
        return _GENESIS
    try:
        return json.loads(last).get("hash", _GENESIS)
    except json.JSONDecodeError:
        return _GENESIS


class JsonlAuditSink:
    """Append one JSON object per decision to *path*."""

    def __init__(self, path: Union[str, Path], *, hash_chain: bool = True, fsync: bool = False) -> None:
        self._path = Path(path)
        self._hash_chain = hash_chain
        self._fsync = fsync
        self._lock = threading.Lock()
        self._prev_hash = _last_hash(self._path)

    @property
    def path(self) -> Path:
        return self._path

    def __call__(self, call: CanonicalToolCall, decision: Decision) -> None:
        record: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "tool": call.name,
            "call_id": call.call_id,
            "action": decision.action.value,
            "reason": decision.reason_code,
            "args_digest": decision.args_digest,
        }
        with self._lock:
            if self._hash_chain:
                record["prev_hash"] = self._prev_hash
                record["hash"] = _hash(self._prev_hash, record)
                self._prev_hash = record["hash"]
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                if self._fsync:
                    handle.flush()
                    os.fsync(handle.fileno())


def verify_chain(path: Union[str, Path]) -> bool:
    """Return True when the hash chain in *path* is intact."""
    log_path = Path(path)
    if not log_path.exists():
        return True
    expected = _GENESIS
    with log_path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            if "hash" not in record or "prev_hash" not in record:
                return False
            if record["prev_hash"] != expected or _hash(expected, record) != record["hash"]:
                return False
            expected = record["hash"]
    return True


class MultiSink:
    """Fan a decision out to several sinks; one failing sink does not stop the rest."""

    def __init__(self, *sinks: Any) -> None:
        self._sinks = tuple(sinks)

    def __call__(self, call: CanonicalToolCall, decision: Decision) -> None:
        for sink in self._sinks:
            try:
                sink(call, decision)
            except Exception:
                log.warning("bizguard: audit sink failed", exc_info=True)