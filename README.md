# MCP Tool Router

Gateway that puts multiple MCP servers behind a single MCP endpoint with auth and per caller controls in front of them

## Status

Work in progress, adding features and cleaning things up as I go

## What it does

- Connects to any number of upstream MCP servers over stdio or HTTP
- Exposes all of their tools through one endpoint and only prefixes names when two servers share a tool name
- Requires a bearer token on every request
- Per caller tool permissions
- Per caller rate limiting
- Caches results for tools marked as cacheable
- Audit log of every tool call
- Keeps running if one upstream fails to start

## Tech Stack

- Python, FastAPI, Uvicorn
- MCP Python SDK
- PyYAML for config

## Running it

```
pip install -r requirements.txt
GATEWAY_TOKENS=dev:secret uvicorn gateway.main:app --app-dir src --port 8000
GATEWAY_TOKEN=secret python scripts/client_demo.py
```

## Config

- GATEWAY_TOKENS sets the allowed tokens as name:token pairs
- GATEWAY_RATE_LIMIT sets calls per minute per caller, default is 60
- servers.yaml lists the upstream servers
- permissions.yaml sets which callers can use which tools

## Tests

```
python -m unittest discover -s tests -t .
```
