"""Unit tests for ForgeTestHarness and tool schema validation."""

from __future__ import annotations

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError

from mcpforge.harness import (
    ForgeTestHarness,
    SchemaValidationError,
    validate_server_schemas,
)


def _build_fixture_server() -> MCPServer:
    mcp = MCPServer("unit-fixture")

    @mcp.tool()
    def multiply(a: int, b: int = 2) -> dict[str, int]:
        """Multiply two integers."""
        return {"product": a * b}

    @mcp.tool()
    async def upper_echo(text: str) -> str:
        """Convert input text to uppercase."""
        if not text.strip():
            raise ToolError("text must be non-empty")
        return text.upper()

    @mcp.resource("mem://greeting", mime_type="text/plain")
    def greeting_resource() -> str:
        """Static greeting."""
        return "welcome to mcpforge"

    @mcp.resource("mem://users/{user_id}", mime_type="application/json")
    def user_resource(user_id: str) -> str:
        """Lookup user by id."""
        if user_id != "42":
            raise ResourceNotFoundError(f"No such user {user_id}")
        return '{"id": "42", "role": "maintainer"}'

    @mcp.prompt()
    def summarize_pr(title: str) -> str:
        """Summarize a pull request."""
        return f"Summarize PR: {title}"

    return mcp


def test_harness_lists_and_calls_sync_and_async_tools() -> None:
    harness = ForgeTestHarness(_build_fixture_server())
    assert harness.tool_names() == ["multiply", "upper_echo"]

    mult = harness.call_tool("multiply", {"a": 7, "b": 6}).assert_ok()
    assert mult.data() == {"product": 42}

    default_b = harness.call_tool("multiply", {"a": 9}).assert_ok()
    assert default_b.data() == {"product": 18}

    echo = harness.call_tool("upper_echo", {"text": "forge"}).assert_ok()
    assert echo.text == "FORGE"


def test_harness_validates_tool_arguments_and_catches_bad_types() -> None:
    harness = ForgeTestHarness(_build_fixture_server())

    schema = harness.get_tool_schema("multiply")
    assert schema["type"] == "object"
    assert schema["required"] == ["a"]

    normalized = harness.validate_tool_arguments("multiply", {"a": 5})
    assert normalized == {"a": 5, "b": 2}

    with pytest.raises(SchemaValidationError, match="Invalid arguments"):
        harness.validate_tool_arguments("multiply", {"a": "not-an-int"})

    with pytest.raises(SchemaValidationError, match="Invalid arguments"):
        harness.validate_tool_arguments("multiply", {})

    with pytest.raises(SchemaValidationError, match="Unexpected argument"):
        harness.validate_tool_arguments("multiply", {"a": 1, "extra": True})

    with pytest.raises(SchemaValidationError, match="Unknown tool"):
        harness.validate_tool_arguments("nonexistent", {})


def test_validate_server_schemas_flags_missing_descriptions() -> None:
    server = MCPServer("undocumented")

    @server.tool()
    def mystery(x: int) -> int:
        return x + 1

    strict_report = validate_server_schemas(server, require_descriptions=True)
    assert not strict_report.valid
    assert any("missing a description" in err for err in strict_report.errors)

    lenient_report = validate_server_schemas(server, require_descriptions=False)
    assert lenient_report.valid


def test_harness_captures_tool_errors_and_raise_on_error() -> None:
    harness = ForgeTestHarness(_build_fixture_server())

    failed = harness.call_tool("upper_echo", {"text": "   "})
    assert failed.is_error
    assert "non-empty" in failed.text

    with pytest.raises(AssertionError, match="upper_echo"):
        failed.assert_ok()

    with pytest.raises(ToolError):
        harness.call_tool("upper_echo", {"text": ""}, raise_on_error=True)

    bad_arg_outcome = harness.call_tool("multiply", {"a": "bad"})
    assert bad_arg_outcome.is_error


def test_harness_reads_static_resources_and_uri_templates() -> None:
    harness = ForgeTestHarness(_build_fixture_server())
    assert len(harness.list_resources()) == 1
    assert len(harness.list_resource_templates()) == 1

    static_res = harness.read_resource("mem://greeting")
    assert static_res.text == "welcome to mcpforge"
    assert static_res.mime_type == "text/plain"

    templated = harness.read_resource("mem://users/42")
    assert templated.data() == {"id": "42", "role": "maintainer"}

    with pytest.raises(ResourceNotFoundError):
        harness.read_resource("mem://users/999")


def test_harness_renders_prompts() -> None:
    harness = ForgeTestHarness(_build_fixture_server())
    prompts = harness.list_prompts()
    assert [p.name for p in prompts] == ["summarize_pr"]

    rendered = harness.get_prompt("summarize_pr", {"title": "Add SQLite authorizer"})
    assert rendered.text == "Summarize PR: Add SQLite authorizer"


async def test_async_harness_methods_inside_event_loop() -> None:
    harness = ForgeTestHarness(_build_fixture_server())

    tools = await harness.alist_tools()
    assert len(tools) == 2

    res = await harness.acall_tool("multiply", {"a": 4, "b": 5})
    assert res.data() == {"product": 20}

    with pytest.raises(RuntimeError, match="Synchronous ForgeTestHarness methods"):
        harness.call_tool("multiply", {"a": 1, "b": 2})
