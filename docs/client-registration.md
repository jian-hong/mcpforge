# Registering MCP Servers with Claude Desktop and Cursor

Servers built with `mcpforge` speak standard Model Context Protocol over `stdio` by default. Any MCP-compatible desktop or IDE client can launch them directly as child processes.

## 1. Locate Your Python Interpreter or Entry Point

Always point desktop clients at the absolute path inside your virtual environment so they do not fall back to the system Python:

```bash
# macOS / Linux
which mcpforge
which python
```

Suppose your virtual environment lives at `/Users/alex/code/mcpforge/.venv`. Use `/Users/alex/code/mcpforge/.venv/bin/python` as the `command`.

## 2. Cursor Configuration

Create `.cursor/mcp.json` in your project root (workspace-scoped) or `~/.cursor/mcp.json` (user-scoped):

```json
{
  "mcpServers": {
    "myserver": {
      "command": "/ABSOLUTE/PATH/TO/.venv/bin/python",
      "args": ["/ABSOLUTE/PATH/TO/myserver/src/myserver/server.py"],
      "env": {
        "PYTHONPATH": "/ABSOLUTE/PATH/TO/myserver/src"
      }
    },
    "forge-filesystem": {
      "command": "/ABSOLUTE/PATH/TO/.venv/bin/python",
      "args": [
        "-m",
        "mcpforge.examples.filesystem_server",
        "--root",
        "/ABSOLUTE/PATH/TO/ALLOWED_DIR"
      ]
    },
    "forge-sqlite": {
      "command": "/ABSOLUTE/PATH/TO/.venv/bin/python",
      "args": [
        "-m",
        "mcpforge.examples.sqlite_server",
        "--db",
        "/ABSOLUTE/PATH/TO/toy_store.db",
        "--seed-demo"
      ]
    },
    "forge-http-fetch": {
      "command": "/ABSOLUTE/PATH/TO/.venv/bin/python",
      "args": [
        "-m",
        "mcpforge.examples.http_fetch_server",
        "--timeout",
        "10"
      ]
    }
  }
}
```

Reload MCP servers from **Cursor Settings -> MCP** and confirm the status indicator turns green.

## 3. Claude Desktop Configuration

Open Claude Desktop's configuration file:

- **macOS**: `~/Library/Application Support/Claude/claude_desktop_config.json`
- **Windows**: `%APPDATA%\Claude\claude_desktop_config.json`
- **Linux**: `~/.config/Claude/claude_desktop_config.json`

Add your server under `"mcpServers"`:

```json
{
  "mcpServers": {
    "myserver": {
      "command": "/ABSOLUTE/PATH/TO/.venv/bin/myserver",
      "args": []
    },
    "toy-sqlite": {
      "command": "/ABSOLUTE/PATH/TO/.venv/bin/python",
      "args": [
        "-m",
        "mcpforge.examples.sqlite_server",
        "--db",
        "/ABSOLUTE/PATH/TO/toy_store.db"
      ]
    }
  }
}
```

Restart Claude Desktop so it spawns the configured `stdio` servers and discovers their tools, resources, and prompts.

## 4. Troubleshooting Checklist

1. **Test over stdio locally first** before debugging client configs:

```bash
mcpforge inspect --stdio "/ABSOLUTE/PATH/TO/.venv/bin/python -m mcpforge.examples.sqlite_server --db ./toy_store.db --seed-demo" --list-tools
```

2. **Never write debug logs to `stdout`**: over `stdio` transport, `stdout` carries newline-delimited JSON-RPC 2.0 messages. Always log diagnostics to `stderr` (`sys.stderr`).
3. **Validate tool schemas** before shipping:

```bash
mcpforge check myserver/src/myserver/server.py
```
