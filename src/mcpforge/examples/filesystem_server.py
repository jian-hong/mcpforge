"""Read-only filesystem MCP server confined to an explicit root directory."""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

_SKIP_DIRS = frozenset({".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache"})


def _resolve_within_root(root_resolved: Path, relative_path: str) -> Path:
    """Resolve `relative_path` under `root_resolved` and reject escapes or symlink breakouts."""
    if "\x00" in relative_path:
        raise ToolError("Path must not contain null bytes.")
    cleaned = relative_path.strip() or "."
    candidate_raw = root_resolved / cleaned
    try:
        resolved = candidate_raw.resolve(strict=False)
    except OSError as exc:
        raise ToolError(f"Invalid path {relative_path!r}: {exc}") from exc

    if not resolved.is_relative_to(root_resolved):
        raise ToolError(f"Access denied: path {relative_path!r} escapes root directory.")
    return resolved


def _is_binary_bytes(sample: bytes) -> bool:
    return b"\x00" in sample


def create_filesystem_server(
    root_dir: Path | str,
    *,
    max_read_bytes: int = 65_536,
    max_search_hits: int = 50,
) -> MCPServer:
    """Create a read-only filesystem MCP server sandboxed to `root_dir`."""
    root_resolved = Path(root_dir).expanduser().resolve()
    if not root_resolved.exists() or not root_resolved.is_dir():
        raise ValueError(f"Filesystem root must be an existing directory: {root_resolved}")
    if max_read_bytes <= 0:
        raise ValueError("max_read_bytes must be positive.")
    if max_search_hits <= 0:
        raise ValueError("max_search_hits must be positive.")

    server = MCPServer(
        "mcpforge-filesystem",
        instructions=(
            f"Read-only filesystem server sandboxed to {root_resolved.name}. "
            "All paths must be relative to the configured root."
        ),
        version="0.1.0",
    )

    @server.tool()
    def list_directory(path: str = ".") -> dict[str, Any]:
        """List files and subdirectories inside a directory relative to the sandbox root."""
        target = _resolve_within_root(root_resolved, path)
        if not target.exists():
            raise ToolError(f"Directory does not exist: {path!r}")
        if not target.is_dir():
            raise ToolError(f"Path is not a directory: {path!r}")

        entries: list[dict[str, Any]] = []
        for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            try:
                resolved_child = child.resolve(strict=False)
            except OSError:
                continue
            if not resolved_child.is_relative_to(root_resolved):
                continue
            is_dir = resolved_child.is_dir()
            size_bytes = resolved_child.stat().st_size if resolved_child.is_file() else 0
            entries.append(
                {
                    "name": child.name,
                    "path": str(resolved_child.relative_to(root_resolved)),
                    "kind": "dir" if is_dir else "file",
                    "size_bytes": size_bytes,
                }
            )

        rel_dir = "." if target == root_resolved else str(target.relative_to(root_resolved))
        return {
            "directory": rel_dir,
            "count": len(entries),
            "entries": entries,
        }

    @server.tool()
    def read_text_file(path: str, max_chars: int = 8_000) -> dict[str, Any]:
        """Read UTF-8 text from a file inside the sandbox root."""
        if max_chars <= 0:
            raise ToolError("max_chars must be positive.")
        target = _resolve_within_root(root_resolved, path)
        if not target.exists():
            raise ToolError(f"File does not exist: {path!r}")
        if not target.is_file():
            raise ToolError(f"Path is not a regular file: {path!r}")

        total_size = target.stat().st_size
        with target.open("rb") as fh:
            raw = fh.read(max_read_bytes + 1)

        if _is_binary_bytes(raw[:4096]):
            raise ToolError(f"Refusing to read binary file as text: {path!r}")

        byte_truncated = len(raw) > max_read_bytes
        raw = raw[:max_read_bytes]
        decoded = raw.decode("utf-8", errors="replace")
        char_truncated = len(decoded) > max_chars
        text = decoded[:max_chars]

        return {
            "path": str(target.relative_to(root_resolved)),
            "size_bytes": total_size,
            "truncated": byte_truncated or char_truncated,
            "content": text,
        }

    @server.tool()
    def search_files(pattern: str, path: str = ".") -> dict[str, Any]:
        """Search UTF-8 text files under the sandbox root using a regex or substring."""
        if not pattern:
            raise ToolError("pattern must not be empty.")
        try:
            compiled = re.compile(pattern, re.IGNORECASE)
        except re.error as exc:
            raise ToolError(f"Invalid regular expression {pattern!r}: {exc}") from exc

        start_dir = _resolve_within_root(root_resolved, path)
        if not start_dir.exists() or not start_dir.is_dir():
            raise ToolError(f"Search directory does not exist: {path!r}")

        matches: list[dict[str, Any]] = []
        truncated = False

        for candidate in sorted(start_dir.rglob("*")):
            if any(part in _SKIP_DIRS for part in candidate.parts):
                continue
            try:
                resolved = candidate.resolve(strict=False)
            except OSError:
                continue
            if not resolved.is_relative_to(root_resolved) or not resolved.is_file():
                continue
            try:
                with resolved.open("rb") as fh:
                    chunk = fh.read(max_read_bytes)
            except OSError:
                continue
            if _is_binary_bytes(chunk[:2048]):
                continue
            text = chunk.decode("utf-8", errors="replace")
            rel_file = str(resolved.relative_to(root_resolved))
            for line_no, line in enumerate(text.splitlines(), start=1):
                if compiled.search(line):
                    matches.append(
                        {
                            "path": rel_file,
                            "line": line_no,
                            "text": line[:240],
                        }
                    )
                    if len(matches) >= max_search_hits:
                        truncated = True
                        break
            if truncated:
                break

        return {
            "pattern": pattern,
            "count": len(matches),
            "truncated": truncated,
            "matches": matches,
        }

    @server.resource("fs://root/metadata", mime_type="application/json")
    def root_metadata() -> str:
        """Describe the sandboxed filesystem root and read limits."""
        file_count = sum(
            1
            for p in root_resolved.rglob("*")
            if p.is_file() and not any(part in _SKIP_DIRS for part in p.parts)
        )
        return json.dumps(
            {
                "root_name": root_resolved.name,
                "read_only": True,
                "max_read_bytes": max_read_bytes,
                "max_search_hits": max_search_hits,
                "visible_files": file_count,
            },
            indent=2,
        )

    return server


def main(argv: Sequence[str] | None = None) -> None:
    """Run the read-only filesystem MCP server over stdio."""
    parser = argparse.ArgumentParser(description="Run mcpforge read-only filesystem MCP server.")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("."),
        help="Root directory exposed in read-only mode (default: current directory).",
    )
    parser.add_argument(
        "--max-read-bytes",
        type=int,
        default=65_536,
        help="Maximum bytes read per file (default: 65536).",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    server = create_filesystem_server(args.root, max_read_bytes=args.max_read_bytes)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
