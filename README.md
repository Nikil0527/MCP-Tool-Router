# MCP Tool Router

Gateway that puts multiple MCP servers behind a single MCP endpoint with auth and per caller controls in front of them

## Status

Work in progress, adding features and cleaning things up as I go

## What it does

- Connects to any number of upstream MCP servers over stdio or HTTP
- Exposes all of their tools, prompts and resources through one endpoint and only prefixes names when two servers share one
- Requires a bearer token on every request
- Per caller permissions for tools and prompts
- Per caller rate limiting
- Caches results for tools marked as cacheable
- Audit log of every tool call
- Timeouts on upstream calls
- Keeps running if an upstream fails to start
- Reconnects to upstreams that die, with backoff
- Health check at /health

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

Or with Docker

```
docker build -t mcp-tool-router .
docker run -p 8000:8000 -e GATEWAY_TOKENS=dev:secret mcp-tool-router
```

## Config

- GATEWAY_TOKENS sets the allowed tokens as name:token pairs
- GATEWAY_RATE_LIMIT sets calls per minute per caller, default is 60
- GATEWAY_AUDIT_LOG writes the audit log to a file as well as stdout
- servers.yaml lists the upstream servers, there are two demo ones in demo_servers
- permissions.yaml sets which callers can use which tools and prompts

## Tests

```
python -m unittest discover -s tests -t .
```
