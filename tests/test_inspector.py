"""Integration tests for `mcpforge inspect` and JSON-RPC wire tracing."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest
from mcp.server.mcpserver import MCPServer

from mcpforge.cli import main as cli_main
from mcpforge.inspector import InspectorSession, load_server_object
from mcpforge.scaffold import ScaffoldConfig, scaffold_project


async def test_inspector_in_memory_records_jsonrpc_handshake_and_tool_call() -> None:
    server = MCPServer("trace-demo")

    @server.tool()
    def add(x: int, y: int) -> dict[str, int]:
        """Sum two integers."""
        return {"sum": x + y}

    seen_directions: list[str] = []
    session = InspectorSession.from_server(
        server,
        on_frame=lambda f: seen_directions.append(f.direction),
    )

    async with session:
        tools = await session.list_tools()
        call_res = await session.call_tool("add", {"x": 19, "y": 23})

    assert [t["name"] for t in tools] == ["add"]
    assert call_res["isError"] is False
    assert call_res["structuredContent"] == {"sum": 42}

    frames = session.frames
    assert len(frames) >= 6
    assert seen_directions == [f.direction for f in frames]

    methods_out = [
        f.payload.get("method")
        for f in frames
        if f.direction == "client->server" and "method" in f.payload
    ]
    assert methods_out == [
        "initialize",
        "notifications/initialized",
        "tools/list",
        "tools/call",
    ]
    for frame in frames:
        assert frame.payload.get("jsonrpc") == "2.0"
        pretty = frame.format_pretty()
        assert "jsonrpc" in pretty


async def test_inspector_stdio_subprocess_roundtrip(tmp_path: Path) -> None:
    (tmp_path / "hello.txt").write_text("stdio wire check\n", encoding="utf-8")
    cmd = [
        sys.executable,
        "-m",
        "mcpforge.examples.filesystem_server",
        "--root",
        str(tmp_path),
    ]
    async with InspectorSession.from_stdio(cmd) as session:
        tools = await session.list_tools()
        result = await session.call_tool("read_text_file", {"path": "hello.txt"})

    assert "read_text_file" in {t["name"] for t in tools}
    assert result["isError"] is False
    assert result["structuredContent"]["content"] == "stdio wire check\n"
    assert any(
        f.direction == "server->client" and "result" in f.payload
        for f in session.frames
    )


def test_cli_inspect_json_report_and_trace_output(tmp_path: Path) -> None:
    scaffolded = scaffold_project(
        ScaffoldConfig(project_name="inspect-target", output_dir=tmp_path)
    )
    server_py = scaffolded.project_dir / "src" / "inspect_target" / "server.py"

    out_json = io.StringIO()
    err_json = io.StringIO()
    rc = cli_main(
        [
            "inspect",
            str(server_py),
            "--list-tools",
            "--list-resources",
            "--list-prompts",
            "--call",
            "ping",
            "--args",
            '{"message": "json-check"}',
            "--json",
        ],
        stdout=out_json,
        stderr=err_json,
    )
    assert rc == 0, err_json.getvalue()
    payload = json.loads(out_json.getvalue())
    assert payload["transport"] == "in-memory"
    assert len(payload["tools"]) == 2
    assert len(payload["resources"]) == 1
    assert len(payload["resource_templates"]) == 1
    assert len(payload["prompts"]) == 1
    assert payload["call_result"]["structuredContent"] == {
        "server": "inspect-target",
        "reply": "json-check",
    }
    assert len(payload["frames"]) >= 10


def test_cli_inspect_returns_nonzero_when_tool_errors(tmp_path: Path) -> None:
    server_py = tmp_path / "failing_server.py"
    server_py.write_text(
        "from mcp.server.mcpserver import MCPServer\n"
        "from mcp.server.mcpserver.exceptions import ToolError\n"
        "mcp = MCPServer('fail-srv')\n"
        "@mcp.tool()\n"
        "def always_fail() -> str:\n"
        "    '''Always fail.'''\n"
        "    raise ToolError('boom')\n",
        encoding="utf-8",
    )
    out = io.StringIO()
    err = io.StringIO()
    rc = cli_main(
        ["inspect", str(server_py), "--call", "always_fail", "--no-trace"],
        stdout=out,
        stderr=err,
    )
    assert rc == 1
    assert "Tool Result [ERROR]: always_fail" in out.getvalue()
    assert "boom" in out.getvalue()


def test_load_server_object_supports_custom_factory_and_errors(tmp_path: Path) -> None:
    custom_py = tmp_path / "custom_srv.py"
    custom_py.write_text(
        "from mcp.server.mcpserver import MCPServer\n"
        "def make_custom() -> MCPServer:\n"
        "    return MCPServer('custom-factory')\n",
        encoding="utf-8",
    )
    loaded = load_server_object(f"{custom_py}:make_custom")
    assert loaded.name == "custom-factory"

    with pytest.raises(ValueError, match="did not expose an MCPServer"):
        load_server_object(f"{custom_py}:missing_attr")

    with pytest.raises(FileNotFoundError):
        load_server_object(str(tmp_path / "does_not_exist.py"))
