"""Local MCP inspector: list capabilities, invoke tools, and capture JSON-RPC wire traffic."""

from __future__ import annotations

import importlib
import importlib.util
import json
import shlex
import sys
import time
from collections.abc import Callable
from pathlib import Path
from types import TracebackType
from typing import Any, Literal

from mcp import Client
from mcp.client._memory import InMemoryTransport
from mcp.client._transport import Transport, TransportStreams
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.server.mcpserver import MCPServer
from mcp.shared._stream_protocols import ReadStream, WriteStream
from mcp.shared.message import SessionMessage
from mcp_types import CallToolResult, Implementation, TextContent
from pydantic import BaseModel, Field

FrameDirection = Literal["client->server", "server->client"]


class JsonRpcFrame(BaseModel):
    """One captured JSON-RPC 2.0 frame exchanged between inspector client and MCP server."""

    seq: int
    direction: FrameDirection
    elapsed_ms: float
    payload: dict[str, Any]

    def format_pretty(self) -> str:
        """Render the JSON-RPC frame with directional arrow and indented JSON."""
        arrow = "-->" if self.direction == "client->server" else "<--"
        header = f"{arrow} [{self.seq:02d}] {self.direction} (+{self.elapsed_ms:.1f} ms)"
        body = json.dumps(self.payload, indent=2, sort_keys=False)
        return f"{header}\n{body}"


class InspectorReport(BaseModel):
    """Structured output captured during an inspector run."""

    target: str
    transport: Literal["in-memory", "stdio"]
    tools: list[dict[str, Any]] = Field(default_factory=list)
    resources: list[dict[str, Any]] = Field(default_factory=list)
    resource_templates: list[dict[str, Any]] = Field(default_factory=list)
    prompts: list[dict[str, Any]] = Field(default_factory=list)
    call_result: dict[str, Any] | None = None
    resource_result: dict[str, Any] | None = None
    prompt_result: dict[str, Any] | None = None
    frames: list[JsonRpcFrame] = Field(default_factory=list)


class _TracingReadStream:
    """Wraps a `ReadStream` to record inbound `server->client` JSON-RPC frames."""

    def __init__(
        self,
        inner: ReadStream[SessionMessage | Exception],
        recorder: Callable[[FrameDirection, SessionMessage], None],
    ) -> None:
        self._inner = inner
        self._recorder = recorder

    @property
    def last_context(self) -> Any:
        return getattr(self._inner, "last_context", None)

    async def receive(self) -> SessionMessage | Exception:
        item = await self._inner.receive()
        if isinstance(item, SessionMessage):
            self._recorder("server->client", item)
        return item

    async def aclose(self) -> None:
        await self._inner.aclose()

    def __aiter__(self) -> _TracingReadStream:
        return self

    async def __anext__(self) -> SessionMessage | Exception:
        try:
            item = await self._inner.__anext__()
        except StopAsyncIteration:
            raise
        if isinstance(item, SessionMessage):
            self._recorder("server->client", item)
        return item

    async def __aenter__(self) -> _TracingReadStream:
        await self._inner.__aenter__()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> bool | None:
        return await self._inner.__aexit__(exc_type, exc_val, exc_tb)


class _TracingWriteStream:
    """Wraps a `WriteStream` to record outbound `client->server` JSON-RPC frames."""

    def __init__(
        self,
        inner: WriteStream[SessionMessage],
        recorder: Callable[[FrameDirection, SessionMessage], None],
    ) -> None:
        self._inner = inner
        self._recorder = recorder

    async def send(self, item: SessionMessage, /) -> None:
        self._recorder("client->server", item)
        await self._inner.send(item)

    async def aclose(self) -> None:
        await self._inner.aclose()

    async def __aenter__(self) -> _TracingWriteStream:
        await self._inner.__aenter__()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> bool | None:
        return await self._inner.__aexit__(exc_type, exc_val, exc_tb)


class TracingTransport:
    """Transport wrapper that records every JSON-RPC `SessionMessage` in order."""

    def __init__(
        self,
        inner: Any,
        *,
        on_frame: Callable[[JsonRpcFrame], None] | None = None,
    ) -> None:
        self._inner = inner
        self._on_frame = on_frame
        self._start_ns = time.perf_counter_ns()
        self.frames: list[JsonRpcFrame] = []

    def _record(self, direction: FrameDirection, session_msg: SessionMessage) -> None:
        elapsed_ms = (time.perf_counter_ns() - self._start_ns) / 1_000_000.0
        payload = session_msg.message.model_dump(by_alias=True, exclude_none=True)
        frame = JsonRpcFrame(
            seq=len(self.frames) + 1,
            direction=direction,
            elapsed_ms=round(elapsed_ms, 2),
            payload=payload,
        )
        self.frames.append(frame)
        if self._on_frame is not None:
            self._on_frame(frame)

    async def __aenter__(self) -> TransportStreams:
        self._start_ns = time.perf_counter_ns()
        read_stream, write_stream = await self._inner.__aenter__()
        return (
            _TracingReadStream(read_stream, self._record),
            _TracingWriteStream(write_stream, self._record),
        )

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> bool | None:
        return await self._inner.__aexit__(exc_type, exc_val, exc_tb)


def load_server_object(spec: str) -> MCPServer:
    """Load an `MCPServer` instance or factory from `path.py[:attr]` or `pkg.mod[:attr]`."""
    target_part, sep, attr_name = spec.partition(":")
    default_attrs = ["mcp", "server", "build_server", "create_server"]
    candidate_attrs = [attr_name] if sep and attr_name else default_attrs

    file_path = Path(target_part)
    if file_path.suffix == ".py" or file_path.exists():
        resolved = file_path.expanduser().resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"Server script not found: {resolved}")
        src_parent = resolved.parent
        # Support src/<pkg>/server.py layouts automatically
        if src_parent.parent.name == "src":
            extra_sys_path = str(src_parent.parent)
        else:
            extra_sys_path = str(src_parent)
        if extra_sys_path not in sys.path:
            sys.path.insert(0, extra_sys_path)
        mod_name = f"_mcpforge_loaded_{resolved.stem}"
        mod_spec = importlib.util.spec_from_file_location(mod_name, resolved)
        if mod_spec is None or mod_spec.loader is None:
            raise ImportError(f"Could not create module spec for {resolved}")
        module = importlib.util.module_from_spec(mod_spec)
        sys.modules[mod_spec.name] = module
        mod_spec.loader.exec_module(module)
    else:
        if "." not in sys.path and "" not in sys.path:
            sys.path.insert(0, ".")
        module = importlib.import_module(target_part)

    for candidate in candidate_attrs:
        if not hasattr(module, candidate):
            continue
        obj = getattr(module, candidate)
        if isinstance(obj, MCPServer):
            return obj
        if callable(obj):
            built = obj()
            if isinstance(built, MCPServer):
                return built
    checked = ", ".join(candidate_attrs)
    raise ValueError(
        f"Target {spec!r} did not expose an MCPServer instance or zero-arg factory "
        f"(checked attributes: {checked})."
    )


class InspectorSession:
    """High-level JSON-RPC inspector session over in-memory or stdio MCP transports."""

    def __init__(
        self,
        transport: TracingTransport,
        *,
        target: str,
        transport_kind: Literal["in-memory", "stdio"],
        protocol_mode: str = "legacy",
    ) -> None:
        self._tracing = transport
        self._target = target
        self._transport_kind: Literal["in-memory", "stdio"] = transport_kind
        self._client = Client(
            _as_transport(transport),
            mode=protocol_mode,
            cache=None,
            client_info=Implementation(name="mcpforge-inspector", version="0.1.0"),
        )

    @classmethod
    def from_server(
        cls,
        server: MCPServer,
        *,
        target: str | None = None,
        on_frame: Callable[[JsonRpcFrame], None] | None = None,
        protocol_mode: str = "legacy",
    ) -> InspectorSession:
        """Create an inspector backed by an in-memory JSON-RPC transport."""
        tracing = TracingTransport(InMemoryTransport(server), on_frame=on_frame)
        return cls(
            tracing,
            target=target or server.name,
            transport_kind="in-memory",
            protocol_mode=protocol_mode,
        )

    @classmethod
    def from_stdio(
        cls,
        command: str | list[str],
        *,
        env: dict[str, str] | None = None,
        cwd: str | Path | None = None,
        on_frame: Callable[[JsonRpcFrame], None] | None = None,
        protocol_mode: str = "legacy",
    ) -> InspectorSession:
        """Create an inspector that launches a child server over stdin/stdout JSON-RPC."""
        parts = shlex.split(command) if isinstance(command, str) else list(command)
        if not parts:
            raise ValueError("Stdio command must not be empty.")
        params = StdioServerParameters(
            command=parts[0],
            args=parts[1:],
            env=env,
            cwd=cwd,
        )
        tracing = TracingTransport(stdio_client(params), on_frame=on_frame)
        target_label = command if isinstance(command, str) else shlex.join(parts)
        return cls(
            tracing,
            target=target_label,
            transport_kind="stdio",
            protocol_mode=protocol_mode,
        )

    @property
    def frames(self) -> list[JsonRpcFrame]:
        """All JSON-RPC frames captured so far in chronological order."""
        return list(self._tracing.frames)

    async def __aenter__(self) -> InspectorSession:
        await self._client.__aenter__()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self._client.__aexit__(exc_type, exc_val, exc_tb)

    async def list_tools(self) -> list[dict[str, Any]]:
        """Send `tools/list` and return tool definitions as plain dicts."""
        res = await self._client.list_tools()
        return [
            {
                "name": t.name,
                "description": t.description or "",
                "inputSchema": t.input_schema,
            }
            for t in res.tools
        ]

    async def list_resources(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Send `resources/list` and `resources/templates/list`."""
        res = await self._client.list_resources()
        tmpl = await self._client.list_resource_templates()
        resources = [
            {
                "name": r.name,
                "uri": str(r.uri),
                "description": r.description or "",
                "mimeType": r.mime_type,
            }
            for r in res.resources
        ]
        templates = [
            {
                "name": t.name,
                "uriTemplate": t.uri_template,
                "description": t.description or "",
                "mimeType": t.mime_type,
            }
            for t in tmpl.resource_templates
        ]
        return resources, templates

    async def list_prompts(self) -> list[dict[str, Any]]:
        """Send `prompts/list` and return prompt definitions."""
        res = await self._client.list_prompts()
        return [
            {
                "name": p.name,
                "description": p.description or "",
                "arguments": [
                    {
                        "name": a.name,
                        "required": bool(a.required),
                        "description": a.description or "",
                    }
                    for a in (p.arguments or [])
                ],
            }
            for p in res.prompts
        ]

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Send `tools/call` and return normalized output."""
        res = await self._client.call_tool(name, arguments or {})
        if isinstance(res, CallToolResult):
            texts = [b.text for b in res.content if isinstance(b, TextContent)]
            return {
                "tool": name,
                "isError": bool(res.is_error),
                "content": texts,
                "structuredContent": res.structured_content,
            }
        return {
            "tool": name,
            "isError": False,
            "content": [],
            "structuredContent": res.model_dump(by_alias=True, exclude_none=True),
        }

    async def read_resource(self, uri: str) -> dict[str, Any]:
        """Send `resources/read` and return normalized resource contents."""
        res = await self._client.read_resource(uri)
        return res.model_dump(by_alias=True, exclude_none=True)

    async def get_prompt(
        self,
        name: str,
        arguments: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Send `prompts/get` and return normalized prompt messages."""
        res = await self._client.get_prompt(name, arguments or {})
        return res.model_dump(by_alias=True, exclude_none=True)

    def build_report(
        self,
        *,
        tools: list[dict[str, Any]] | None = None,
        resources: list[dict[str, Any]] | None = None,
        resource_templates: list[dict[str, Any]] | None = None,
        prompts: list[dict[str, Any]] | None = None,
        call_result: dict[str, Any] | None = None,
        resource_result: dict[str, Any] | None = None,
        prompt_result: dict[str, Any] | None = None,
    ) -> InspectorReport:
        """Assemble a complete `InspectorReport` including recorded JSON-RPC frames."""
        return InspectorReport(
            target=self._target,
            transport=self._transport_kind,
            tools=tools or [],
            resources=resources or [],
            resource_templates=resource_templates or [],
            prompts=prompts or [],
            call_result=call_result,
            resource_result=resource_result,
            prompt_result=prompt_result,
            frames=self.frames,
        )


def _as_transport(tracing: TracingTransport) -> Transport:
    """Satisfy static typing for `Client(transport)`."""
    return tracing  # type: ignore[return-value]
