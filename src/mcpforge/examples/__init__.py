"""Ready-to-run example MCP servers shipped with mcpforge."""

from mcpforge.examples.filesystem_server import create_filesystem_server
from mcpforge.examples.http_fetch_server import create_http_fetch_server
from mcpforge.examples.sqlite_server import create_sqlite_server, seed_toy_sqlite_db

__all__ = [
    "create_filesystem_server",
    "create_http_fetch_server",
    "create_sqlite_server",
    "seed_toy_sqlite_db",
]
