"""HTTP fetch MCP server with SSRF host protections, size caps, and optional HTML stripping."""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
import socket
from collections.abc import Sequence
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlsplit

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError


class _TextExtractor(HTMLParser):
    """Minimal stdlib HTML-to-text extractor skipping script and style elements."""

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        if tag.lower() in {"script", "style", "noscript"}:
            self._skip_depth += 1
        elif tag.lower() in {"p", "div", "br", "li", "h1", "h2", "h3", "tr"}:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript"} and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._chunks.append(data)

    def get_text(self) -> str:
        joined = "".join(self._chunks)
        lines = [" ".join(line.split()) for line in joined.splitlines()]
        collapsed = "\n".join(line for line in lines if line)
        return re.sub(r"\n{3,}", "\n\n", collapsed).strip()


def strip_html_tags(raw_html: str) -> str:
    """Convert an HTML document into compact plain text."""
    parser = _TextExtractor()
    parser.feed(raw_html)
    parser.close()
    return parser.get_text()


def _is_disallowed_ip(addr: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def _validate_url(
    url: str,
    *,
    allow_private_hosts: bool,
    allowed_hosts: frozenset[str] | None,
    resolve_dns: bool,
) -> str:
    parsed = urlsplit(url.strip())
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ToolError(
            f"Unsupported URL scheme {parsed.scheme!r}; only 'http' and 'https' are allowed."
        )
    if not parsed.hostname:
        raise ToolError("URL must include a valid hostname.")
    if parsed.username or parsed.password:
        raise ToolError("URLs containing userinfo credentials are not permitted.")

    host = parsed.hostname.lower()
    if allowed_hosts is not None and host not in allowed_hosts:
        raise ToolError(f"Host {host!r} is not in the configured allowed_hosts list.")

    if not allow_private_hosts:
        if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
            raise ToolError(f"Refusing to fetch loopback or local hostname: {host!r}")
        try:
            ip_literal = ipaddress.ip_address(host)
        except ValueError:
            ip_literal = None

        if ip_literal is not None:
            if _is_disallowed_ip(ip_literal):
                raise ToolError(f"Refusing to fetch non-public IP address: {ip_literal}")
        elif resolve_dns:
            try:
                infos = socket.getaddrinfo(host, parsed.port or 80, type=socket.SOCK_STREAM)
            except socket.gaierror as exc:
                raise ToolError(f"DNS resolution failed for {host!r}: {exc}") from exc
            for info in infos:
                sockaddr = info[4][0]
                ip_obj = ipaddress.ip_address(sockaddr)
                if _is_disallowed_ip(ip_obj):
                    raise ToolError(
                        f"Refusing to fetch {host!r}: resolves to non-public IP {ip_obj}"
                    )

    return url.strip()


def create_http_fetch_server(
    *,
    timeout_seconds: float = 10.0,
    max_bytes: int = 131_072,
    allow_private_hosts: bool = False,
    allowed_hosts: Sequence[str] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MCPServer:
    """Create an HTTP fetch MCP server with SSRF and response size safeguards."""
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive.")
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive.")

    normalized_allowlist = (
        frozenset(h.strip().lower() for h in allowed_hosts if h.strip())
        if allowed_hosts is not None
        else None
    )
    # Skip live DNS resolution when a mock/custom transport is injected for offline testing
    resolve_dns = transport is None

    server = MCPServer(
        "mcpforge-http-fetch",
        instructions="Fetch public HTTP/HTTPS resources with response size and host safety limits.",
        version="0.1.0",
    )

    @server.tool()
    async def fetch_url(
        url: str,
        max_chars: int = 8_000,
        strip_html: bool = False,
    ) -> dict[str, Any]:
        """Perform an HTTP GET request and return status, content-type, and bounded text."""
        if max_chars <= 0:
            raise ToolError("max_chars must be positive.")
        checked_url = _validate_url(
            url,
            allow_private_hosts=allow_private_hosts,
            allowed_hosts=normalized_allowlist,
            resolve_dns=resolve_dns,
        )

        async with httpx.AsyncClient(
            transport=transport,
            timeout=timeout_seconds,
            follow_redirects=False,
            headers={"User-Agent": "mcpforge-http-fetch/0.1.0"},
        ) as client:
            try:
                async with client.stream("GET", checked_url) as response:
                    collected = bytearray()
                    byte_truncated = False
                    async for chunk in response.aiter_bytes():
                        remaining = max_bytes + 1 - len(collected)
                        if remaining <= 0:
                            byte_truncated = True
                            break
                        collected.extend(chunk[:remaining])
                        if len(collected) > max_bytes:
                            byte_truncated = True
                            break
                    status_code = response.status_code
                    content_type = response.headers.get("content-type", "")
                    encoding = response.encoding or "utf-8"
            except httpx.HTTPError as exc:
                raise ToolError(f"HTTP request failed: {exc}") from exc

        raw_bytes = bytes(collected[:max_bytes])
        body_text = raw_bytes.decode(encoding, errors="replace")
        if strip_html and "html" in content_type.lower():
            body_text = strip_html_tags(body_text)

        char_truncated = len(body_text) > max_chars
        return {
            "url": checked_url,
            "status_code": status_code,
            "content_type": content_type,
            "truncated": byte_truncated or char_truncated,
            "body": body_text[:max_chars],
        }

    @server.tool()
    async def fetch_headers(url: str) -> dict[str, Any]:
        """Perform an HTTP HEAD request and return status code and response headers."""
        checked_url = _validate_url(
            url,
            allow_private_hosts=allow_private_hosts,
            allowed_hosts=normalized_allowlist,
            resolve_dns=resolve_dns,
        )
        async with httpx.AsyncClient(
            transport=transport,
            timeout=timeout_seconds,
            follow_redirects=False,
            headers={"User-Agent": "mcpforge-http-fetch/0.1.0"},
        ) as client:
            try:
                response = await client.head(checked_url)
            except httpx.HTTPError as exc:
                raise ToolError(f"HTTP HEAD request failed: {exc}") from exc

        headers_dict = {k.lower(): v for k, v in response.headers.items()}
        return {
            "url": checked_url,
            "status_code": response.status_code,
            "headers": headers_dict,
        }

    @server.resource("http-fetch://policy", mime_type="application/json")
    def fetch_policy() -> str:
        """Return active HTTP fetch security and size policy."""
        return json.dumps(
            {
                "allowed_schemes": ["http", "https"],
                "allow_private_hosts": allow_private_hosts,
                "allowed_hosts": sorted(normalized_allowlist) if normalized_allowlist else None,
                "max_bytes": max_bytes,
                "timeout_seconds": timeout_seconds,
            },
            indent=2,
        )

    return server


def main(argv: Sequence[str] | None = None) -> None:
    """Run the HTTP fetch MCP server over stdio."""
    parser = argparse.ArgumentParser(description="Run mcpforge HTTP fetch MCP server.")
    parser.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        help="Per-request timeout in seconds (default: 10.0).",
    )
    parser.add_argument(
        "--max-bytes",
        type=int,
        default=131_072,
        help="Maximum response body size in bytes (default: 131072).",
    )
    parser.add_argument(
        "--allow-host",
        action="append",
        dest="allowed_hosts",
        help="Restrict requests to specific hostnames (repeatable).",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    server = create_http_fetch_server(
        timeout_seconds=args.timeout,
        max_bytes=args.max_bytes,
        allowed_hosts=args.allowed_hosts,
    )
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
