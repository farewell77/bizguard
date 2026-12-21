import json

from bizguard import Guard, Policy
from bizguard.audit import JsonlAuditSink, verify_chain


def _guard_with_sink(sink):
    policy = Policy.from_dict(
        {"tools": {"t": {"rules": [{"when": "args.secret == 's3cr3t'", "action": "deny", "reason": "LEAK"}]}}}
    )
    return Guard(policy, audit_sink=sink)


def test_audit_writes_and_verifies(tmp_path):
    path = tmp_path / "audit.jsonl"
    guard = _guard_with_sink(JsonlAuditSink(path))

    guard.check("t", {"secret": "s3cr3t"})
    guard.check("t", {"secret": "ok"})

    assert verify_chain(path) is True
    text = path.read_text(encoding="utf-8")
    assert "s3cr3t" not in text  # argument values never land in the log

    records = [json.loads(line) for line in text.splitlines()]
    assert records[0]["action"] == "deny"
    assert records[0]["reason"] == "LEAK"
    assert records[0]["args_digest"]


def test_audit_detects_tampering(tmp_path):
    path = tmp_path / "audit.jsonl"
    guard = _guard_with_sink(JsonlAuditSink(path))
    guard.check("t", {"secret": "a"})
    guard.check("t", {"secret": "b"})

    lines = path.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[0])
    record["reason"] = "TAMPERED"
    lines[0] = json.dumps(record)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    assert verify_chain(path) is False


def test_audit_without_hash_chain(tmp_path):
    path = tmp_path / "plain.jsonl"
    guard = _guard_with_sink(JsonlAuditSink(path, hash_chain=False))
    guard.check("t", {"secret": "x"})
    assert verify_chain(path) is False  # no hash fields present