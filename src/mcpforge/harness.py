"""Fixture harness for unit-testing MCPServer tools, resources, prompts, and schemas."""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

import anyio
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import MCPServerError, ToolError
from mcp_types import (
    CallToolResult,
    GetPromptResult,
    InputRequiredResult,
    Prompt,
    Resource,
    ResourceTemplate,
    TextContent,
    Tool,
)
from pydantic import BaseModel, Field, ValidationError

_TOOL_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
_T = TypeVar("_T")


class SchemaValidationError(ValueError):
    """Raised when tool arguments or tool definitions violate expected JSON Schema rules."""


class ServerSchemaReport(BaseModel):
    """Validation report for all tools, resources, and prompts registered on an MCPServer."""

    valid: bool
    errors: list[str] = Field(default_factory=list)
    tool_count: int = 0
    resource_count: int = 0
    resource_template_count: int = 0
    prompt_count: int = 0


class ToolCallOutcome(BaseModel):
    """Ergonomic wrapper around an MCP tool execution result for unit assertions."""

    tool_name: str
    is_error: bool
    texts: list[str] = Field(default_factory=list)
    structured: dict[str, Any] | None = None

    @property
    def text(self) -> str:
        """Concatenated text blocks returned by the tool."""
        return "\n".join(self.texts)

    def json(self) -> Any:
        """Return structured dict output if available, otherwise parse JSON text output."""
        if self.structured is not None:
            if set(self.structured.keys()) == {"result"} and self.texts:
                try:
                    parsed = json.loads(self.text)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    pass
            return self.structured
        return json.loads(self.text)

    def assert_ok(self) -> ToolCallOutcome:
        """Raise AssertionError with the tool's error payload if `is_error` is True."""
        if self.is_error:
            raise AssertionError(f"Tool {self.tool_name!r} failed: {self.text}")
        return self


class ResourceReadOutcome(BaseModel):
    """Wrapper around `MCPServer.read_resource` contents."""

    uri: str
    mime_type: str | None = None
    chunks: list[str | bytes] = Field(default_factory=list)

    @property
    def text(self) -> str:
        """Decode and join resource chunks as UTF-8 text."""
        parts: list[str] = []
        for chunk in self.chunks:
            if isinstance(chunk, bytes):
                parts.append(chunk.decode("utf-8", errors="replace"))
            else:
                parts.append(chunk)
        return "\n".join(parts)

    def json(self) -> Any:
        """Parse the resource text as JSON."""
        return json.loads(self.text)


class PromptRenderOutcome(BaseModel):
    """Wrapper around `MCPServer.get_prompt` messages."""

    name: str
    description: str | None = None
    messages: list[dict[str, Any]] = Field(default_factory=list)

    @property
    def text(self) -> str:
        """Concatenate text message contents for straightforward prompt assertions."""
        collected: list[str] = []
        for msg in self.messages:
            content = msg.get("content")
            if isinstance(content, dict) and content.get("type") == "text":
                collected.append(str(content.get("text", "")))
        return "\n".join(collected)


def _run_sync(coro_fn: Callable[[], Awaitable[_T]]) -> _T:
    """Execute an async callable synchronously when not already inside a running event loop."""
    try:
        anyio.get_current_task()
    except RuntimeError:
        return anyio.run(coro_fn)
    raise RuntimeError(
        "Synchronous ForgeTestHarness methods cannot be called inside a running async loop; "
        "use the `a*` async counterparts (e.g. `await harness.acall_tool(...)`)."
    )


async def avalidate_server_schemas(
    server: MCPServer,
    *,
    require_descriptions: bool = True,
) -> ServerSchemaReport:
    """Validate tool names, descriptions, and JSON Schema invariants on an MCPServer."""
    errors: list[str] = []
    tools = await server.list_tools()
    resources = await server.list_resources()
    templates = await server.list_resource_templates()
    prompts = await server.list_prompts()

    seen_tools: set[str] = set()
    for tool in tools:
        if not _TOOL_NAME_RE.match(tool.name):
            errors.append(
                f"Tool name {tool.name!r} does not match '^[a-zA-Z0-9_-]{{1,64}}$'."
            )
        if tool.name in seen_tools:
            errors.append(f"Duplicate tool name: {tool.name!r}.")
        seen_tools.add(tool.name)

        if require_descriptions and not (tool.description and tool.description.strip()):
            errors.append(f"Tool {tool.name!r} is missing a description.")

        schema = tool.input_schema
        if not isinstance(schema, dict):
            errors.append(f"Tool {tool.name!r} input_schema must be a JSON object.")
            continue
        if schema.get("type") != "object":
            errors.append(
                f"Tool {tool.name!r} input_schema root type must be 'object', "
                f"got {schema.get('type')!r}."
            )
        props = schema.get("properties", {})
        if not isinstance(props, dict):
            errors.append(f"Tool {tool.name!r} input_schema.properties must be a dict.")
            props = {}
        required = schema.get("required", [])
        if not isinstance(required, list):
            errors.append(f"Tool {tool.name!r} input_schema.required must be a list.")
        else:
            for req_key in required:
                if req_key not in props:
                    errors.append(
                        f"Tool {tool.name!r} lists required key {req_key!r} "
                        "absent from input_schema.properties."
                    )

    for prompt in prompts:
        if require_descriptions and not (prompt.description and prompt.description.strip()):
            errors.append(f"Prompt {prompt.name!r} is missing a description.")

    return ServerSchemaReport(
        valid=not errors,
        errors=errors,
        tool_count=len(tools),
        resource_count=len(resources),
        resource_template_count=len(templates),
        prompt_count=len(prompts),
    )


def validate_server_schemas(
    server: MCPServer,
    *,
    require_descriptions: bool = True,
) -> ServerSchemaReport:
    """Synchronous wrapper around `avalidate_server_schemas`."""
    return _run_sync(
        lambda: avalidate_server_schemas(server, require_descriptions=require_descriptions)
    )


class ForgeTestHarness:
    """Lightweight fixture harness for testing MCPServer handlers without spinning up a client.

    Provides both synchronous helpers (`call_tool`, `list_tools`, `read_resource`, `get_prompt`)
    and `a*` async methods for `pytest-asyncio` / `anyio` tests.
    """

    def __init__(self, server: MCPServer) -> None:
        self.server = server

    async def alist_tools(self) -> list[Tool]:
        """List all tools registered on the server."""
        return await self.server.list_tools()

    def list_tools(self) -> list[Tool]:
        """Synchronously list all tools registered on the server."""
        return _run_sync(self.alist_tools)

    def tool_names(self) -> list[str]:
        """Return registered tool names in registration order."""
        return [tool.name for tool in self.list_tools()]

    def get_tool_schema(self, name: str) -> dict[str, Any]:
        """Return the JSON Schema `input_schema` for a single tool."""
        for tool in self.list_tools():
            if tool.name == name:
                return dict(tool.input_schema)
        raise KeyError(f"Unknown tool: {name!r}")

    def validate_tool_arguments(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Validate tool input arguments against the server's Pydantic parameter model."""
        tool_def = self.server._tool_manager.get_tool(name)
        if tool_def is None:
            raise SchemaValidationError(f"Unknown tool: {name!r}")
        payload = arguments or {}
        if not isinstance(payload, dict):
            raise SchemaValidationError(f"Arguments for {name!r} must be a dict.")
        arg_model = tool_def.fn_metadata.arg_model
        unknown_keys = set(payload) - set(arg_model.model_fields)
        if unknown_keys:
            sorted_unknown = ", ".join(sorted(unknown_keys))
            raise SchemaValidationError(
                f"Unexpected argument(s) for tool {name!r}: {sorted_unknown}"
            )
        try:
            validated = arg_model.model_validate(payload)
        except ValidationError as exc:
            raise SchemaValidationError(
                f"Invalid arguments for tool {name!r}: {exc}"
            ) from exc
        return validated.model_dump()

    async def acall_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        raise_on_error: bool = False,
    ) -> ToolCallOutcome:
        """Invoke a tool directly on the server and normalize its output."""
        payload = arguments or {}
        try:
            raw = await self.server.call_tool(name, payload)
        except ToolError as exc:
            if raise_on_error:
                raise
            return ToolCallOutcome(
                tool_name=name,
                is_error=True,
                texts=[str(exc)],
                structured=None,
            )

        if isinstance(raw, InputRequiredResult):
            return ToolCallOutcome(
                tool_name=name,
                is_error=False,
                texts=[],
                structured={"result_type": "input_required"},
            )

        assert isinstance(raw, CallToolResult)
        texts = [
            block.text
            for block in raw.content
            if isinstance(block, TextContent)
        ]
        structured = (
            dict(raw.structured_content)
            if isinstance(raw.structured_content, dict)
            else None
        )
        outcome = ToolCallOutcome(
            tool_name=name,
            is_error=bool(raw.is_error),
            texts=texts,
            structured=structured,
        )
        if raise_on_error and outcome.is_error:
            raise ToolError(outcome.text)
        return outcome

    def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        raise_on_error: bool = False,
    ) -> ToolCallOutcome:
        """Synchronously invoke a tool directly on the server."""
        return _run_sync(
            lambda: self.acall_tool(name, arguments, raise_on_error=raise_on_error)
        )

    async def alist_resources(self) -> list[Resource]:
        """List static resources registered on the server."""
        return await self.server.list_resources()

    def list_resources(self) -> list[Resource]:
        """Synchronously list static resources registered on the server."""
        return _run_sync(self.alist_resources)

    async def alist_resource_templates(self) -> list[ResourceTemplate]:
        """List resource URI templates registered on the server."""
        return await self.server.list_resource_templates()

    def list_resource_templates(self) -> list[ResourceTemplate]:
        """Synchronously list resource URI templates registered on the server."""
        return _run_sync(self.alist_resource_templates)

    async def aread_resource(self, uri: str) -> ResourceReadOutcome:
        """Read a resource or URI template directly on the server."""
        result = await self.server.read_resource(uri)
        if isinstance(result, InputRequiredResult):
            return ResourceReadOutcome(uri=uri, mime_type=None, chunks=[])
        items = list(result)
        mime_type = items[0].mime_type if items else None
        chunks = [item.content for item in items]
        return ResourceReadOutcome(uri=uri, mime_type=mime_type, chunks=chunks)

    def read_resource(self, uri: str) -> ResourceReadOutcome:
        """Synchronously read a resource or URI template."""
        return _run_sync(lambda: self.aread_resource(uri))

    async def alist_prompts(self) -> list[Prompt]:
        """List prompts registered on the server."""
        return await self.server.list_prompts()

    def list_prompts(self) -> list[Prompt]:
        """Synchronously list prompts registered on the server."""
        return _run_sync(self.alist_prompts)

    async def aget_prompt(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
    ) -> PromptRenderOutcome:
        """Render a prompt template directly on the server."""
        result = await self.server.get_prompt(name, arguments or {})
        if isinstance(result, InputRequiredResult):
            return PromptRenderOutcome(name=name, description=None, messages=[])
        assert isinstance(result, GetPromptResult)
        messages = [msg.model_dump(by_alias=True, exclude_none=True) for msg in result.messages]
        return PromptRenderOutcome(
            name=name,
            description=result.description,
            messages=messages,
        )

    def get_prompt(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
    ) -> PromptRenderOutcome:
        """Synchronously render a prompt template."""
        return _run_sync(lambda: self.aget_prompt(name, arguments))


__all__ = [
    "ForgeTestHarness",
    "MCPServerError",
    "PromptRenderOutcome",
    "ResourceReadOutcome",
    "SchemaValidationError",
    "ServerSchemaReport",
    "ToolCallOutcome",
    "avalidate_server_schemas",
    "validate_server_schemas",
]
