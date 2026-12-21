"""M18: Ed25519-signed audit log and multi-sink fan-out."""

import json

import pytest

from bizguard import Guard, MultiSink, Policy
from bizguard.signed_audit import SignedJsonlAuditSink, verify_signed_log


def _key():
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    return Ed25519PrivateKey.generate()


def test_signed_log_roundtrip(tmp_path):
    key = _key()
    path = tmp_path / "audit.jsonl"
    guard = Guard(Policy.empty(), audit_sink=SignedJsonlAuditSink(path, key))
    guard.check("a", {})
    guard.check("b", {})
    assert verify_signed_log(path, key.public_key()) is True


def test_tampering_is_detected(tmp_path):
    key = _key()
    path = tmp_path / "audit.jsonl"
    guard = Guard(Policy.empty(), audit_sink=SignedJsonlAuditSink(path, key))
    guard.check("a", {})
    guard.check("b", {})
    lines = path.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[0])
    record["reason"] = "OK_TAMPERED"
    lines[0] = json.dumps(record)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert verify_signed_log(path, key.public_key()) is False


def test_byte_seed_key(tmp_path):
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    seed = bytes(range(32))
    path = tmp_path / "audit.jsonl"
    guard = Guard(Policy.empty(), audit_sink=SignedJsonlAuditSink(path, seed))
    guard.check("a", {})
    assert verify_signed_log(path, Ed25519PrivateKey.from_private_bytes(seed).public_key()) is True


def test_multisink_isolates_a_failing_sink():
    seen = []

    def broken(call, decision):
        raise RuntimeError("boom")

    def good(call, decision):
        seen.append(decision.reason_code)

    sink = MultiSink(broken, good)
    Guard(Policy.empty(), audit_sink=sink).check("a", {})
    assert seen  # the good sink still ran despite the broken one