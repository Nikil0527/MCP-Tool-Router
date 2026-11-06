"""audit log of tool calls, one json object per line"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone

from mcp.server.auth.middleware.auth_context import get_access_token

log = logging.getLogger("gateway.audit")


def setup(path: str | None = None) -> None:
    for handler in log.handlers[:]:
        log.removeHandler(handler)
        handler.close()
    log.addHandler(logging.StreamHandler())
    if path:
        log.addHandler(logging.FileHandler(path, encoding="utf-8"))
    log.setLevel(logging.INFO)
    log.propagate = False


setup(os.environ.get("GATEWAY_AUDIT_LOG"))


def caller() -> str:
    token = get_access_token()
    return token.client_id if token else "anonymous"


def record(who: str, tool: str, ok: bool, ms: float, reason: str | None = None) -> None:
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "caller": who,
        "tool": tool,
        "ok": ok,
        "ms": round(ms, 1),
    }
    if reason:
        entry["reason"] = reason
    log.info(json.dumps(entry))
