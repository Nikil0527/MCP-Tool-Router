"""load and validate the upstream list from servers.yaml"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class ServerConfig:
    name: str
    transport: str
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    cache: dict[str, float] = field(default_factory=dict)


def load_config(path: str | Path = "servers.yaml") -> list[ServerConfig]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    entries = raw.get("servers") or []

    servers: list[ServerConfig] = []
    for entry in entries:
        name = entry["name"]
        if any(s.name == name for s in servers):
            raise ValueError(f"duplicate server name {name!r}")
        transport = entry.get("transport", "stdio")
        # only stdio is supported for now so reject anything else early
        if transport != "stdio":
            raise ValueError(
                f"server {name!r}: transport {transport!r} is not supported yet"
            )
        servers.append(
            ServerConfig(
                name=name,
                transport=transport,
                command=entry["command"],
                args=list(entry.get("args", [])),
                env=dict(entry.get("env", {})),
                cache={
                    tool: float(ttl)
                    for tool, ttl in (entry.get("cache") or {}).items()
                },
            )
        )

    if not servers:
        raise ValueError(f"{path}: no servers configured")
    return servers
