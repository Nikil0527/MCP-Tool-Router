"""per-caller tool permissions"""

from __future__ import annotations

from pathlib import Path

import yaml


class Permissions:
    def __init__(self, default: list[str] | None, callers: dict[str, list[str]]) -> None:
        self._default = default
        self._callers = callers

    def allowed(self, caller: str, tool: str) -> bool:
        rules = self._callers.get(caller, self._default)
        if rules is None:
            return False
        return "*" in rules or tool in rules


def load_permissions(path: str | Path = "permissions.yaml") -> Permissions:
    p = Path(path)
    if not p.exists():
        return Permissions(["*"], {})
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    default = raw.get("default")
    if isinstance(default, str):
        default = [default]
    callers = {name: list(tools) for name, tools in (raw.get("callers") or {}).items()}
    return Permissions(default, callers)
