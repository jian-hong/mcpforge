"""Read-only SQLite MCP server with engine-level write blocking and toy DB seeder."""

from __future__ import annotations

import argparse
import re
import sqlite3
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

_ALLOWED_PRAGMAS = frozenset(
    {"table_info", "table_xinfo", "index_list", "index_info", "foreign_key_list", "query_only"}
)
_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _readonly_authorizer(
    action_code: int,
    param1: str | None,
    _param2: str | None,
    _db_name: str | None,
    _trigger_name: str | None,
) -> int:
    """SQLite authorizer callback permitting strictly read-only operations."""
    if action_code in (
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
    ):
        return sqlite3.SQLITE_OK
    if action_code == sqlite3.SQLITE_PRAGMA and (param1 or "").lower() in _ALLOWED_PRAGMAS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def seed_toy_sqlite_db(db_path: Path | str, *, overwrite: bool = True) -> Path:
    """Create a deterministic toy store SQLite database for demos and integration tests."""
    resolved = Path(db_path).expanduser().resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    if resolved.exists():
        if not overwrite:
            raise FileExistsError(f"Database already exists: {resolved}")
        resolved.unlink()

    conn = sqlite3.connect(resolved)
    try:
        conn.executescript(
            """
            CREATE TABLE customers (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                tier TEXT NOT NULL,
                country TEXT NOT NULL
            );

            CREATE TABLE products (
                id INTEGER PRIMARY KEY,
                sku TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                unit_price_cents INTEGER NOT NULL
            );

            CREATE TABLE orders (
                id INTEGER PRIMARY KEY,
                customer_id INTEGER NOT NULL REFERENCES customers(id),
                product_id INTEGER NOT NULL REFERENCES products(id),
                quantity INTEGER NOT NULL,
                status TEXT NOT NULL,
                ordered_on TEXT NOT NULL
            );

            INSERT INTO customers (id, name, tier, country) VALUES
                (1, 'Ada Lovelace', 'pro', 'GB'),
                (2, 'Grace Hopper', 'enterprise', 'US'),
                (3, 'Ken Thompson', 'pro', 'US'),
                (4, 'Radia Perlman', 'starter', 'US');

            INSERT INTO products (id, sku, title, category, unit_price_cents) VALUES
                (1, 'HW-KEY-01', 'Split Mechanical Keyboard', 'hardware', 18900),
                (2, 'HW-MON-27', '27-inch 4K Reference Monitor', 'hardware', 44900),
                (3, 'SW-TRACE-1', 'JSON-RPC Packet Analyzer', 'software', 4900),
                (4, 'SW-SANDBOX', 'Local Container Sandbox', 'software', 9900),
                (5, 'BK-PROTO-2', 'Protocol Design Handbook', 'books', 3900);

            INSERT INTO orders (id, customer_id, product_id, quantity, status, ordered_on) VALUES
                (101, 1, 1, 1, 'shipped', '2026-11-02'),
                (102, 1, 3, 2, 'paid', '2026-11-10'),
                (103, 2, 2, 2, 'shipped', '2026-11-14'),
                (104, 2, 4, 5, 'paid', '2026-11-20'),
                (105, 3, 1, 1, 'shipped', '2026-11-25'),
                (106, 3, 5, 3, 'paid', '2026-12-01'),
                (107, 4, 5, 1, 'pending', '2026-12-05');
            """
        )
        conn.commit()
    finally:
        conn.close()
    return resolved


@contextmanager
def _open_readonly(db_path: Path, *, timeout_seconds: float = 2.0) -> Iterator[sqlite3.Connection]:
    uri = f"file:{quote(str(db_path))}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=timeout_seconds)
    conn.row_factory = sqlite3.Row
    deadline = time.monotonic() + timeout_seconds

    def _check_deadline() -> int:
        return 1 if time.monotonic() > deadline else 0

    try:
        conn.execute("PRAGMA query_only = ON")
        conn.set_authorizer(_readonly_authorizer)
        conn.set_progress_handler(_check_deadline, 5_000)
        yield conn
    finally:
        conn.close()


def _read_schema_ddl(conn: sqlite3.Connection) -> list[dict[str, str]]:
    cursor = conn.execute(
        """
        SELECT name, sql
        FROM sqlite_master
        WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
        ORDER BY name
        """
    )
    return [{"table": str(row["name"]), "ddl": str(row["sql"] or "")} for row in cursor.fetchall()]


def create_sqlite_server(
    db_path: Path | str,
    *,
    max_rows: int = 100,
    query_timeout_seconds: float = 2.0,
) -> MCPServer:
    """Create a read-only SQLite MCP server backed by `db_path`."""
    resolved_db = Path(db_path).expanduser().resolve()
    if not resolved_db.exists() or not resolved_db.is_file():
        raise FileNotFoundError(f"SQLite database file not found: {resolved_db}")
    if max_rows <= 0 or max_rows > 1_000:
        raise ValueError("max_rows must be between 1 and 1000.")

    server = MCPServer(
        "mcpforge-sqlite",
        instructions=(
            f"Read-only SQLite query server connected to {resolved_db.name}. "
            "Only SELECT / WITH read queries are permitted."
        ),
        version="0.1.0",
    )

    @server.tool()
    def list_tables() -> dict[str, Any]:
        """List all user tables in the SQLite database along with row counts."""
        with _open_readonly(resolved_db, timeout_seconds=query_timeout_seconds) as conn:
            tables_meta = _read_schema_ddl(conn)
            items: list[dict[str, Any]] = []
            for entry in tables_meta:
                tbl = entry["table"]
                if not _IDENTIFIER_RE.match(tbl):
                    continue
                count_row = conn.execute(f'SELECT COUNT(*) AS n FROM "{tbl}"').fetchone()
                items.append(
                    {
                        "name": tbl,
                        "row_count": int(count_row["n"]) if count_row else 0,
                    }
                )
        return {"database": resolved_db.name, "tables": items}

    @server.tool()
    def describe_table(table_name: str) -> dict[str, Any]:
        """Return column names, types, nullability, and primary key flags for a table."""
        if not _IDENTIFIER_RE.match(table_name):
            raise ToolError(f"Invalid table identifier: {table_name!r}")
        with _open_readonly(resolved_db, timeout_seconds=query_timeout_seconds) as conn:
            existing = {entry["table"] for entry in _read_schema_ddl(conn)}
            if table_name not in existing:
                raise ToolError(f"Unknown table: {table_name!r}")
            cols_cur = conn.execute(f'PRAGMA table_info("{table_name}")')
            columns = [
                {
                    "name": str(row["name"]),
                    "type": str(row["type"]),
                    "not_null": bool(row["notnull"]),
                    "default": row["dflt_value"],
                    "primary_key": bool(row["pk"]),
                }
                for row in cols_cur.fetchall()
            ]
        return {"table": table_name, "columns": columns}

    @server.tool()
    def query_readonly(sql: str, limit: int = 50) -> dict[str, Any]:
        """Execute a single read-only SQL query and return bounded rows as JSON objects."""
        cleaned = sql.strip()
        if not cleaned:
            raise ToolError("SQL query must not be empty.")
        if not sqlite3.complete_statement(cleaned if cleaned.endswith(";") else f"{cleaned};"):
            raise ToolError("SQL statement is incomplete.")
        # Reject multi-statement batches cleanly before execution
        trimmed_body = cleaned[:-1].strip() if cleaned.endswith(";") else cleaned
        if ";" in trimmed_body:
            raise ToolError("Only a single SQL statement is allowed per call.")
        if limit <= 0:
            raise ToolError("limit must be positive.")

        effective_limit = min(limit, max_rows)
        with _open_readonly(resolved_db, timeout_seconds=query_timeout_seconds) as conn:
            try:
                cursor = conn.execute(trimmed_body)
                if cursor.description is None:
                    raise ToolError(
                        "Query produced no result columns; only read queries are allowed."
                    )
                columns = [col[0] for col in cursor.description]
                fetched = cursor.fetchmany(effective_limit + 1)
            except sqlite3.DatabaseError as exc:
                raise ToolError(f"SQLite rejected query: {exc}") from exc

        truncated = len(fetched) > effective_limit
        rows = [dict(zip(columns, tuple(row), strict=False)) for row in fetched[:effective_limit]]
        return {
            "columns": columns,
            "row_count": len(rows),
            "truncated": truncated,
            "rows": rows,
        }

    @server.resource("sqlite://schema", mime_type="text/plain")
    def database_schema() -> str:
        """Full CREATE TABLE DDL schema of the connected SQLite database."""
        with _open_readonly(resolved_db, timeout_seconds=query_timeout_seconds) as conn:
            ddl_entries = _read_schema_ddl(conn)
        if not ddl_entries:
            return "-- (no user tables)"
        return "\n\n".join(f"{item['ddl']};" for item in ddl_entries)

    @server.prompt()
    def draft_sql_query(question: str) -> str:
        """Build a prompt with the live SQLite schema to answer a data question."""
        with _open_readonly(resolved_db, timeout_seconds=query_timeout_seconds) as conn:
            ddl_entries = _read_schema_ddl(conn)
        schema_block = "\n\n".join(f"{item['ddl']};" for item in ddl_entries)
        return (
            "Given the following SQLite schema, write a single read-only SELECT query "
            f"that answers the question.\n\nSchema:\n{schema_block}\n\nQuestion: {question}"
        )

    return server


def main(argv: Sequence[str] | None = None) -> None:
    """Run the read-only SQLite MCP server over stdio."""
    parser = argparse.ArgumentParser(description="Run mcpforge read-only SQLite MCP server.")
    parser.add_argument(
        "--db",
        type=Path,
        required=True,
        help="Path to the SQLite database file.",
    )
    parser.add_argument(
        "--seed-demo",
        action="store_true",
        help="Populate --db with the mcpforge toy store dataset if the file does not exist.",
    )
    parser.add_argument(
        "--max-rows",
        type=int,
        default=100,
        help="Maximum rows returned per query (default: 100).",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.seed_demo and not args.db.exists():
        seed_toy_sqlite_db(args.db)
    server = create_sqlite_server(args.db, max_rows=args.max_rows)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
