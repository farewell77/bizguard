"""Ed25519-signed JSONL audit log (optional; install with ``pip install bizguard[signing]``).

Each record keeps the hash chain from :mod:`bizguard.audit` and adds a ``sig``:
an Ed25519 signature over the record payload (everything except ``sig``). A public
key holder can prove a record was written by the private key holder and was not
edited. Like the plain sink, records never carry argument or context values.
"""

from __future__ import annotations

import base64
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Union

from .audit import _GENESIS, _hash, _last_hash, _payload
from .canonical import CanonicalToolCall
from .decisions import Decision

try:  # pragma: no cover - depends on the environment
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    _HAVE_CRYPTO = True
except ImportError:  # pragma: no cover
    _HAVE_CRYPTO = False


def _require_crypto() -> None:
    if not _HAVE_CRYPTO:  # pragma: no cover
        raise ImportError("Signed audit needs cryptography. Install it with `pip install bizguard[signing]`.")


def _sign(private_key: Any, message: bytes) -> str:
    return base64.b64encode(private_key.sign(message)).decode("ascii")


def _verify(public_key: Any, message: bytes, signature: str) -> bool:
    try:
        public_key.verify(base64.b64decode(signature), message)
        return True
    except Exception:
        return False


class SignedJsonlAuditSink:
    """Append one Ed25519-signed JSON record per decision to *path*."""

    def __init__(self, path: Union[str, Path], private_key: Any, *, fsync: bool = False) -> None:
        _require_crypto()
        if isinstance(private_key, (bytes, bytearray)):
            private_key = Ed25519PrivateKey.from_private_bytes(bytes(private_key))
        self._path = Path(path)
        self._key = private_key
        self._fsync = fsync
        self._lock = threading.Lock()
        self._prev_hash = _last_hash(self._path)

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
            record["prev_hash"] = self._prev_hash
            record["hash"] = _hash(self._prev_hash, record)
            record["sig"] = _sign(self._key, _payload(record).encode("utf-8"))
            self._prev_hash = record["hash"]
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                if self._fsync:
                    handle.flush()
                    os.fsync(handle.fileno())


def verify_signed_log(path: Union[str, Path], public_key: Any) -> bool:
    """Return True when the hash chain and every signature in *path* are intact."""
    _require_crypto()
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
            if not {"hash", "prev_hash", "sig"} <= record.keys():
                return False
            if record["prev_hash"] != expected:
                return False
            reduced = {key: value for key, value in record.items() if key != "sig"}
            if _hash(expected, reduced) != record["hash"]:
                return False
            if not _verify(public_key, _payload(reduced).encode("utf-8"), record["sig"]):
                return False
            expected = record["hash"]
    return True