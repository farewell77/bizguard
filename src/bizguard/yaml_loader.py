"""Load a Policy from YAML text or a file.

PyYAML is an optional dependency: install with ``pip install bizguard[yaml]``.
``yaml.safe_load`` is used, so arbitrary Python tags are rejected.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Union

from .policy import Policy


def _safe_load(text: str) -> Any:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise ImportError(
            "YAML support needs PyYAML. Install it with `pip install bizguard[yaml]`."
        ) from exc
    return yaml.safe_load(text)


def load_policy_text(text: str) -> Policy:
    """Parse YAML *text* into a validated :class:`Policy`."""
    data = _safe_load(text)
    if data is None:
        data = {}
    return Policy.from_dict(data)


def load_policy_file(path: Union[str, Path]) -> Policy:
    """Read a YAML file and parse it into a validated :class:`Policy`."""
    return load_policy_text(Path(path).read_text(encoding="utf-8"))