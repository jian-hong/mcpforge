# mcpforge

[![CI](https://github.com/jian-hong/mcpforge/actions/workflows/ci.yml/badge.svg)](https://github.com/jian-hong/mcpforge/actions/workflows/ci.yml)

A toolkit to scaffold, test and ship Model Context Protocol (MCP) servers in Python.

![mcpforge demo: scaffold, implement tool, inspect JSON-RPC traffic](assets/demo.gif)

## Features

- **Project Scaffolder (`mcpforge new`)**: Generate a typed Python MCP server package (`tools.py`, `resources.py`, `prompts.py`, `server.py`, `pyproject.toml`, and passing `pytest` suite) in one command.
- **Local JSON-RPC Inspector (`mcpforge inspect`)**: Connect to any in-process or `stdio` MCP server, list tools/resources/prompts, invoke handlers, and print directional JSON-RPC 2.0 wire frames (`-->` and `<--`).
- **Zero-Client Unit Test Harness (`ForgeTestHarness`)**: Validate tool JSON Schemas, argument Pydantic models, resources, URI templates, and prompt outputs directly in `pytest` without spinning up an external client.
- **Reference Example Servers**:
  - `mcpforge.examples.filesystem_server` -- read-only directory listing, UTF-8 file reading, and regex search confined to an explicit sandbox root.
  - `mcpforge.examples.sqlite_server` -- read-only SQLite inspector backed by `mode=ro`, `PRAGMA query_only = ON`, and an engine-level `sqlite3` authorizer.
  - `mcpforge.examples.http_fetch_server` -- HTTP `GET`/`HEAD` fetcher with SSRF private-IP blocking, response byte caps, and optional HTML-to-text extraction.

## Install

Requires **Python 3.11+** and pins the official MCP Python SDK (`mcp==2.3.0`).

```bash
git clone https://github.com/jian-hong/mcpforge.git
cd mcpforge
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Quickstart

### 1. Scaffold a New Server

```bash
mcpforge new myserver
cd myserver
```

This creates:

```text
myserver/
  pyproject.toml
  README.md
  src/myserver/
    __init__.py
    tools.py        # @mcp.tool() handlers
    resources.py    # @mcp.resource() static + URI template handlers
    prompts.py      # @mcp.prompt() templates
    server.py       # MCPServer entrypoint (stdio)
  tests/
    test_server.py  # ForgeTestHarness unit tests
```

### 2. Implement a Tool and Validate Schemas

Add a typed tool to `src/myserver/tools.py`:

```python
import re
from mcp.server.mcpserver import MCPServer


def register_tools(mcp: MCPServer) -> None:
    @mcp.tool()
    def slugify(title: str) -> dict[str, str]:
        """Convert a human-readable title into a URL-safe slug."""
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        return {"title": title, "slug": slug}
```

Verify that every tool and prompt exposes a valid name, description, and JSON Schema:

```bash
mcpforge check src/myserver/server.py
```

### 3. Unit-Test Without a Full Client

`ForgeTestHarness` lets you test tools, resources, prompts, and input validation directly in `pytest`:

```python
from mcpforge import ForgeTestHarness
from myserver.server import build_server


def test_slugify_tool() -> None:
    harness = ForgeTestHarness(build_server())
    result = harness.call_tool("slugify", {"title": "Ship MCP Servers Faster"}).assert_ok()
    assert result.json() == {
        "title": "Ship MCP Servers Faster",
        "slug": "ship-mcp-servers-faster",
    }
```

### 4. Inspect Live JSON-RPC 2.0 Traffic

Run `mcpforge inspect` against a Python server file/module or any `--stdio` command:

```bash
mcpforge inspect src/myserver/server.py --list-tools \
  --call slugify --args '{"title": "Ship MCP Servers Faster"}'
```

Sample output:

```text
=== JSON-RPC Traffic ===
--> [01] client->server (+0.5 ms)
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "initialize", ...
}
...
--> [06] client->server (+2.1 ms)
{
  "jsonrpc": "2.0",
  "id": 3,
  "method": "tools/call",
  "params": {
    "name": "slugify",
    "arguments": { "title": "Ship MCP Servers Faster" }
  }
}
<-- [07] server->client (+3.4 ms)
{
  "jsonrpc": "2.0",
  "id": 3,
  "result": {
    "isError": false,
    "structuredContent": {
      "title": "Ship MCP Servers Faster",
      "slug": "ship-mcp-servers-faster"
    }
  }
}
```

Pass `--no-trace` for summary-only output or `--json` for machine-readable reports.

## Demo: Toy SQLite Database Server

Generate the deterministic toy store SQLite database (`customers`, `products`, `orders`) and query it over real `stdio` JSON-RPC pipes:

```bash
# 1. Seed ./toy_store.db
mcpforge demo-db toy_store.db

# 2. List tables and run a JOIN aggregation query over stdio
mcpforge inspect \
  --stdio "python -m mcpforge.examples.sqlite_server --db toy_store.db" \
  --list-tools \
  --call query_readonly \
  --args '{"sql": "SELECT c.name, SUM(o.quantity * p.unit_price_cents) AS spend_cents FROM orders o JOIN customers c ON c.id = o.customer_id JOIN products p ON p.id = o.product_id GROUP BY c.name ORDER BY spend_cents DESC", "limit": 3}'
```

Write attempts (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ATTACH`) are blocked at the SQLite engine layer via `mode=ro` URI connections, `PRAGMA query_only = ON`, and `sqlite3.Connection.set_authorizer`.

### Other Built-in Example Servers

```bash
# Read-only filesystem server confined to ./docs
mcpforge inspect \
  --stdio "python -m mcpforge.examples.filesystem_server --root ./docs" \
  --call list_directory --args '{"path": "."}'

# HTTP fetch server with SSRF private-network blocking
mcpforge inspect \
  --stdio "python -m mcpforge.examples.http_fetch_server --timeout 10" \
  --list-tools
```

## Registering with Cursor and Claude Desktop

Add an entry to `.cursor/mcp.json` (Cursor) or `claude_desktop_config.json` (Claude Desktop):

```json
{
  "mcpServers": {
    "toy-sqlite": {
      "command": "/ABSOLUTE/PATH/TO/.venv/bin/python",
      "args": [
        "-m",
        "mcpforge.examples.sqlite_server",
        "--db",
        "/ABSOLUTE/PATH/TO/toy_store.db",
        "--seed-demo"
      ]
    }
  }
}
```

See [docs/client-registration.md](docs/client-registration.md) for platform-specific config paths, `PYTHONPATH` tips, and `stdio` debugging steps.

## Development and Testing

```bash
ruff check src tests scripts
pytest -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for contributor workflow and [ROADMAP.md](ROADMAP.md) for upcoming enhancements.

## License

[MIT](LICENSE)
