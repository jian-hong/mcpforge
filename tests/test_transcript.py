"""Tests for golden JSON-RPC transcript helpers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from mcp.server.mcpserver import MCPServer

from mcpforge.inspector import InspectorSession
from mcpforge.transcript import (
    assert_transcript_matches,
    load_golden_transcript,
    normalize_frame_payload,
    save_golden_transcript,
)


@pytest.mark.asyncio
async def test_save_and_assert_golden_transcript_roundtrip(tmp_path: Path) -> None:
    server = MCPServer("transcript-demo")

    @server.tool()
    def echo(text: str) -> dict[str, str]:
        """Echo text."""
        return {"text": text}

    async with InspectorSession.from_server(server) as session:
        tools = await session.list_tools()
        call = await session.call_tool("echo", {"text": "stable"})
        report = session.build_report(tools=tools, call_result=call)

    golden_file = tmp_path / "echo.golden.json"
    save_golden_transcript(golden_file, report)
    loaded = load_golden_transcript(golden_file)
    assert loaded.target == report.target
    assert_transcript_matches(golden_file, report)


def test_normalize_frame_payload_strips_timing() -> None:
    frame = {
        "seq": 3,
        "elapsed_ms": 12.5,
        "direction": "client->server",
        "payload": {"jsonrpc": "2.0", "method": "tools/list", "id": 2},
    }
    normalized = normalize_frame_payload(frame)
    assert "seq" not in normalized
    assert "elapsed_ms" not in normalized
    assert normalized["payload"]["method"] == "tools/list"


@pytest.mark.asyncio
async def test_assert_transcript_mismatch_detects_payload_change(tmp_path: Path) -> None:
    server = MCPServer("transcript-demo")

    @server.tool()
    def echo(text: str) -> dict[str, str]:
        """Echo text."""
        return {"text": text}

    async with InspectorSession.from_server(server) as session:
        tools = await session.list_tools()
        call = await session.call_tool("echo", {"text": "stable"})
        report = session.build_report(tools=tools, call_result=call)

    golden_file = tmp_path / "bad.golden.json"
    save_golden_transcript(golden_file, report)
    data = json.loads(golden_file.read_text(encoding="utf-8"))
    data["frames"][0]["payload"]["id"] = 99999
    golden_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    with pytest.raises(AssertionError, match="frame"):
        assert_transcript_matches(golden_file, report)
