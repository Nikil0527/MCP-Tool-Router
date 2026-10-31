"""load and validate the upstream list from servers.yaml"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

TRANSPORTS = ("stdio", "http")


@dataclass
class ServerConfig:
    name: str
    transport: str
    command: str = ""
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    url: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    cache: dict[str, float] = field(default_factory=dict)
    timeout: float = 30.0


def _expand(values: dict | None) -> dict[str, str]:
    # lets secrets stay in the environment as ${VAR} instead of in the file
    out = {}
    for k, v in (values or {}).items():
        expanded = os.path.expandvars(str(v))
        missing = re.search(r"\$\{(\w+)\}", expanded)
        if missing:
            raise ValueError(f"{k}: environment variable {missing.group(1)} is not set")
        out[k] = expanded
    return out


def load_config(path: str | Path = "servers.yaml") -> list[ServerConfig]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    entries = raw.get("servers") or []

    servers: list[ServerConfig] = []
    for entry in entries:
        name = entry["name"]
        if any(s.name == name for s in servers):
            raise ValueError(f"duplicate server name {name!r}")
        transport = entry.get("transport", "stdio")
        if transport not in TRANSPORTS:
            raise ValueError(f"server {name!r}: unknown transport {transport!r}")
        if transport == "stdio" and not entry.get("command"):
            raise ValueError(f"server {name!r}: stdio upstreams need a command")
        if transport == "http" and not entry.get("url"):
            raise ValueError(f"server {name!r}: http upstreams need a url")
        timeout = float(entry.get("timeout", 30))
        if timeout <= 0:
            raise ValueError(f"server {name!r}: timeout must be positive")
        servers.append(
            ServerConfig(
                name=name,
                transport=transport,
                command=entry.get("command", ""),
                args=list(entry.get("args", [])),
                env=_expand(entry.get("env")),
                url=entry.get("url", ""),
                headers=_expand(entry.get("headers")),
                cache={
                    tool: float(ttl)
                    for tool, ttl in (entry.get("cache") or {}).items()
                },
                timeout=timeout,
            )
        )

    if not servers:
        raise ValueError(f"{path}: no servers configured")
    return servers
