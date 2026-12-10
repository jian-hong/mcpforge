"""Integration and security tests for the 3 built-in example MCP servers."""

from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest

from mcpforge.examples.filesystem_server import create_filesystem_server
from mcpforge.examples.http_fetch_server import create_http_fetch_server
from mcpforge.examples.sqlite_server import create_sqlite_server, seed_toy_sqlite_db
from mcpforge.harness import ForgeTestHarness, avalidate_server_schemas
from mcpforge.inspector import InspectorSession


async def test_filesystem_server_lists_reads_and_searches_under_inspector(tmp_path: Path) -> None:
    sandbox = tmp_path / "workspace"
    (sandbox / "docs").mkdir(parents=True)
    (sandbox / "docs" / "guide.md").write_text(
        "# Guide\nConfigure JSON-RPC tracing carefully.\n",
        encoding="utf-8",
    )
    (sandbox / "notes.txt").write_text("todo: ship release\n", encoding="utf-8")

    server = create_filesystem_server(sandbox)
    assert (await avalidate_server_schemas(server)).valid

    async with InspectorSession.from_server(server) as session:
        listing = await session.call_tool("list_directory", {"path": "."})
        assert not listing["isError"]
        names = [e["name"] for e in listing["structuredContent"]["entries"]]
        assert names == ["docs", "notes.txt"]

        read_doc = await session.call_tool("read_text_file", {"path": "docs/guide.md"})
        assert not read_doc["isError"]
        assert "JSON-RPC tracing" in read_doc["structuredContent"]["content"]

        hits = await session.call_tool("search_files", {"pattern": "json-rpc"})
        assert not hits["isError"]
        assert hits["structuredContent"]["count"] == 1
        assert hits["structuredContent"]["matches"][0]["path"] == "docs/guide.md"

        meta = await session.read_resource("fs://root/metadata")
        assert '"read_only": true' in meta["contents"][0]["text"]


def test_filesystem_server_blocks_path_traversal_and_symlink_escape(tmp_path: Path) -> None:
    outside_secret = tmp_path / "secret.txt"
    outside_secret.write_text("top-secret-token", encoding="utf-8")

    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    (sandbox / "safe.txt").write_text("public", encoding="utf-8")
    escape_link = sandbox / "escape_link.txt"
    escape_link.symlink_to(outside_secret)

    harness = ForgeTestHarness(create_filesystem_server(sandbox))

    unsafe_paths = [
        "../secret.txt",
        "../../etc/passwd",
        str(outside_secret),
        "escape_link.txt",
    ]
    for unsafe_path in unsafe_paths:
        res = harness.call_tool("read_text_file", {"path": unsafe_path})
        assert res.is_error, f"Expected error for unsafe path {unsafe_path!r}"
        assert "top-secret-token" not in res.text

    null_res = harness.call_tool("read_text_file", {"path": "safe.txt\x00.md"})
    assert null_res.is_error


def test_filesystem_server_rejects_binary_files_and_truncates_large_text(tmp_path: Path) -> None:
    (tmp_path / "blob.bin").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    (tmp_path / "long.txt").write_text("abcdefghij" * 50, encoding="utf-8")

    harness = ForgeTestHarness(create_filesystem_server(tmp_path, max_read_bytes=120))

    bin_res = harness.call_tool("read_text_file", {"path": "blob.bin"})
    assert bin_res.is_error
    assert "binary" in bin_res.text.lower()

    long_res = harness.call_tool(
        "read_text_file", {"path": "long.txt", "max_chars": 40}
    ).assert_ok()
    payload = long_res.data()
    assert payload["truncated"] is True
    assert len(payload["content"]) == 40


async def test_sqlite_server_toy_db_queries_schema_and_prompts_under_inspector(
    tmp_path: Path,
) -> None:
    db_file = seed_toy_sqlite_db(tmp_path / "toy.db")
    server = create_sqlite_server(db_file)
    assert (await avalidate_server_schemas(server)).valid

    async with InspectorSession.from_server(server) as session:
        tables_res = await session.call_tool("list_tables")
        assert not tables_res["isError"]
        by_name = {t["name"]: t["row_count"] for t in tables_res["structuredContent"]["tables"]}
        assert by_name == {"customers": 4, "orders": 7, "products": 5}

        desc_res = await session.call_tool("describe_table", {"table_name": "products"})
        col_names = [c["name"] for c in desc_res["structuredContent"]["columns"]]
        assert col_names == ["id", "sku", "title", "category", "unit_price_cents"]

        sql = (
            "SELECT c.name, SUM(o.quantity * p.unit_price_cents) AS spend_cents "
            "FROM orders o "
            "JOIN customers c ON c.id = o.customer_id "
            "JOIN products p ON p.id = o.product_id "
            "GROUP BY c.name "
            "ORDER BY spend_cents DESC"
        )
        query_res = await session.call_tool("query_readonly", {"sql": sql, "limit": 2})
        assert not query_res["isError"]
        qdata = query_res["structuredContent"]
        assert qdata["truncated"] is True
        assert qdata["rows"][0] == {"name": "Grace Hopper", "spend_cents": 139300}

        schema_res = await session.read_resource("sqlite://schema")
        assert "CREATE TABLE orders" in schema_res["contents"][0]["text"]

        prompt_res = await session.get_prompt(
            "draft_sql_query", {"question": "Which products sold the most units?"}
        )
        prompt_text = prompt_res["messages"][0]["content"]["text"]
        assert "CREATE TABLE products" in prompt_text
        assert "Which products sold the most units?" in prompt_text


@pytest.mark.parametrize(
    "forbidden_sql",
    [
        "DELETE FROM orders WHERE id = 101",
        "UPDATE customers SET tier = 'free' WHERE id = 1",
        "INSERT INTO customers (id, name, tier, country) VALUES (99, 'Mallory', 'pro', 'US')",
        "DROP TABLE orders",
        "CREATE TABLE hacked (x INT)",
        "ATTACH DATABASE ':memory:' AS aux",
        "SELECT 1; DROP TABLE customers",
    ],
)
def test_sqlite_server_blocks_all_write_and_ddl_statements(
    tmp_path: Path, forbidden_sql: str
) -> None:
    db_file = seed_toy_sqlite_db(tmp_path / "protected.db")
    harness = ForgeTestHarness(create_sqlite_server(db_file))

    attempt = harness.call_tool("query_readonly", {"sql": forbidden_sql})
    assert attempt.is_error

    after = harness.call_tool("list_tables").assert_ok().data()
    counts = {t["name"]: t["row_count"] for t in after["tables"]}
    assert counts == {"customers": 4, "orders": 7, "products": 5}


async def test_sqlite_server_stdio_cli_with_seed_demo(tmp_path: Path) -> None:
    db_path = tmp_path / "auto_seeded.db"
    cmd = [
        sys.executable,
        "-m",
        "mcpforge.examples.sqlite_server",
        "--db",
        str(db_path),
        "--seed-demo",
    ]
    async with InspectorSession.from_stdio(cmd) as session:
        res = await session.call_tool(
            "query_readonly",
            {"sql": "SELECT COUNT(*) AS total_orders FROM orders"},
        )
    assert db_path.is_file()
    assert res["structuredContent"]["rows"] == [{"total_orders": 7}]


async def test_http_fetch_server_get_html_stripping_and_head_with_mock_transport() -> None:
    def _mock_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "HEAD":
            return httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8", "x-demo": "ok"},
            )
        if request.url.path == "/page":
            html = (
                "<html><head><style>body{color:red}</style>"
                "<script>alert('ignore')</script></head>"
                "<body><h1>MCP Spec</h1><p>JSON-RPC 2.0 transport.</p></body></html>"
            )
            return httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8"},
                text=html,
            )
        return httpx.Response(200, headers={"content-type": "text/plain"}, text="Z" * 500)

    mock_transport = httpx.MockTransport(_mock_handler)
    server = create_http_fetch_server(max_bytes=250, transport=mock_transport)
    assert (await avalidate_server_schemas(server)).valid

    async with InspectorSession.from_server(server) as session:
        stripped = await session.call_tool(
            "fetch_url",
            {"url": "https://docs.example.org/page", "strip_html": True},
        )
        assert not stripped["isError"]
        body = stripped["structuredContent"]["body"]
        assert "MCP Spec" in body
        assert "JSON-RPC 2.0 transport." in body
        assert "alert" not in body

        capped = await session.call_tool("fetch_url", {"url": "https://docs.example.org/big"})
        assert capped["structuredContent"]["truncated"] is True
        assert len(capped["structuredContent"]["body"]) == 250

        head_res = await session.call_tool(
            "fetch_headers", {"url": "https://docs.example.org/page"}
        )
        assert head_res["structuredContent"]["status_code"] == 200
        assert head_res["structuredContent"]["headers"]["x-demo"] == "ok"

        policy = await session.read_resource("http-fetch://policy")
        assert '"allow_private_hosts": false' in policy["contents"][0]["text"]


@pytest.mark.parametrize(
    "blocked_url",
    [
        "file:///etc/passwd",
        "ftp://files.example.org/pub",
        "http://localhost:8000/admin",
        "http://127.0.0.1:8080/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.15/internal",
        "http://[::1]:9000/",
        "https://user:secret@example.org/private",
    ],
)
def test_http_fetch_server_blocks_ssrf_schemes_and_private_ips(blocked_url: str) -> None:
    transport = httpx.MockTransport(lambda _req: httpx.Response(200, text="should-not-reach"))
    harness = ForgeTestHarness(create_http_fetch_server(transport=transport))

    outcome = harness.call_tool("fetch_url", {"url": blocked_url})
    assert outcome.is_error
    assert "should-not-reach" not in outcome.text


def test_http_fetch_server_enforces_allowed_hosts_allowlist() -> None:
    transport = httpx.MockTransport(lambda _req: httpx.Response(200, text="allowed-payload"))
    harness = ForgeTestHarness(
        create_http_fetch_server(
            allowed_hosts=["api.example.org"],
            transport=transport,
        )
    )

    ok_res = harness.call_tool("fetch_url", {"url": "https://api.example.org/v1"}).assert_ok()
    assert ok_res.data()["body"] == "allowed-payload"

    denied = harness.call_tool("fetch_url", {"url": "https://other.example.org/v1"})
    assert denied.is_error
    assert "allowed_hosts" in denied.text
