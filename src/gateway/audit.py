"""audit log of tool calls"""

from __future__ import annotations

import logging

from mcp.server.auth.middleware.auth_context import get_access_token

log = logging.getLogger("gateway.audit")
if not log.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s audit %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


def caller() -> str:
    token = get_access_token()
    return token.client_id if token else "anonymous"


def record(who: str, tool: str, ok: bool, ms: float) -> None:
    log.info("%s %s %s %.0fms", who, tool, "ok" if ok else "error", ms)
