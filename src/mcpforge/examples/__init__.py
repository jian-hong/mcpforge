"""Ready-to-run example MCP servers shipped with mcpforge."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mcpforge.examples.filesystem_server import create_filesystem_server
    from mcpforge.examples.http_fetch_server import create_http_fetch_server
    from mcpforge.examples.sqlite_server import create_sqlite_server, seed_toy_sqlite_db

__all__ = [
    "create_filesystem_server",
    "create_http_fetch_server",
    "create_sqlite_server",
    "seed_toy_sqlite_db",
]


def __getattr__(name: str) -> Any:
    if name == "create_filesystem_server":
        from mcpforge.examples.filesystem_server import create_filesystem_server

        return create_filesystem_server
    if name == "create_http_fetch_server":
        from mcpforge.examples.http_fetch_server import create_http_fetch_server

        return create_http_fetch_server
    if name in {"create_sqlite_server", "seed_toy_sqlite_db"}:
        from mcpforge.examples import sqlite_server

        return getattr(sqlite_server, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
