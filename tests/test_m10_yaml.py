
import pytest

from bizguard import Guard
from bizguard.yaml_loader import load_policy_file, load_policy_text

YAML = """
tools:
  t:
    requires_context: true
    rules:
      - when: "args.x > 1"
        action: deny
        reason: TOO_BIG
"""


def test_yaml_policy_roundtrip():
    policy = load_policy_text(YAML)
    assert Guard(policy).check("t", {"x": 2}, context={}).denied
    assert Guard(policy).check("t", {"x": 0}, context={}).allowed


def test_yaml_invalid_syntax_raises():
    with pytest.raises(Exception):
        load_policy_text("tools: [unclosed")


def test_yaml_rejects_unsafe_python_tags():
    with pytest.raises(Exception):
        load_policy_text("x: !!python/object/apply:os.system ['echo pwned']")


def test_load_from_file(tmp_path):
    path = tmp_path / "policy.yaml"
    path.write_text(YAML, encoding="utf-8")
    policy = load_policy_file(path)
    assert Guard(policy).check("t", {"x": 5}, context={}).reason_code == "TOO_BIG"