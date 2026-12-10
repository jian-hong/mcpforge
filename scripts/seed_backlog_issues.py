"""Idempotently open the 15 mcpforge roadmap backlog issues on GitHub.

Usage:
    GITHUB_TOKEN=... python scripts/seed_backlog_issues.py --repo jian-hong/mcpforge
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

BACKLOG_ISSUES: list[tuple[str, str]] = [
    (
        "TypeScript scaffold twin",
        "Add an optional `--lang typescript` target to `mcpforge new` that emits an equivalent "
        "`@modelcontextprotocol/sdk` server layout (tools, resources, prompts, and Vitest harness) "
        "matching the Python project conventions.",
    ),
    (
        "Auth middleware sketch (token gate)",
        "Provide a lightweight bearer-token verification middleware helper for Streamable HTTP "
        "and SSE MCP servers, including constant-time token comparison and clear unauthorized "
        "responses.",
    ),
    (
        "Rate limiting and audit log helpers",
        "Add composable server wrappers for per-tool token-bucket rate limiting and structured "
        "JSONL audit logging (timestamp, tool name, caller metadata, latency, and error flag).",
    ),
    (
        "OpenAPI -> MCP tools generator",
        "Build `mcpforge import-openapi <spec.json|yaml>` to generate typed Python tool stubs "
        "and Pydantic input models from OpenAPI 3.0/3.1 operation definitions.",
    ),
    (
        "Streaming tool results",
        "Add examples and `ForgeTestHarness` assertions for incremental progress notifications "
        "and chunked/streaming tool outputs on long-running MCP tool calls.",
    ),
    (
        "Resource templates with URI patterns",
        "Expand resource template helpers with typed URI parameter converters, wildcard path "
        "matching helpers, and automated URI template conformance checks in `mcpforge check`.",
    ),
    (
        "Prompt pack loader",
        "Support loading versioned prompt templates from declarative YAML/Markdown files on disk "
        "with frontmatter argument schemas and hot-reload during local development.",
    ),
    (
        "Docker image for an example server",
        "Ship a multi-stage rootless `Dockerfile` and compose snippet demonstrating containerized "
        "deployment of the read-only SQLite and HTTP fetch example servers.",
    ),
    (
        "Compatibility matrix across MCP clients",
        "Document and continuously verify protocol behavior (tools, resources, URI templates, "
        "prompts, structuredContent) across Claude Desktop, Cursor, VS Code Copilot, and Zed.",
    ),
    (
        "Fuzz JSON-RPC inputs",
        "Add property-based and malformed-frame fuzz tests targeting stdio framing, invalid "
        "UTF-8 sequences, oversized payloads, and unexpected JSON-RPC parameter shapes.",
    ),
    (
        "Telemetry hooks",
        "Expose optional OpenTelemetry span/metric hooks around tool dispatch, resource reads, "
        "and JSON-RPC transport frames without adding required runtime dependencies.",
    ),
    (
        '"Golden transcript" regression tests',
        "Allow recording an `InspectorReport` JSON-RPC transcript to a fixture file and replaying "
        "it in `pytest` to detect unintended schema or wire-response regressions.",
    ),
    (
        "Publish helper to PyPI (twine workflow)",
        "Add `mcpforge publish-check` and a reusable GitHub Actions release workflow using "
        "Trusted Publishing (OIDC) + `build` + `twine check`.",
    ),
    (
        "VS Code / Cursor debug launch configs",
        "Emit optional `.vscode/launch.json` and `.cursor/mcp.json` configurations in "
        "`mcpforge new` so developers can attach a debugger to stdio MCP servers in one click.",
    ),
    (
        "Cookbook: wrap sqlprobe / routevault as MCP tools",
        "Write an end-to-end cookbook guide showing how to wrap existing Python CLI/library "
        "utilities (`sqlprobe` and `routevault`) as safe, schema-validated MCP servers.",
    ),
]


def _github_request(
    method: str,
    url: str,
    *,
    token: str,
    payload: dict[str, Any] | None = None,
) -> Any:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "mcpforge-backlog-seeder",
            **({"Content-Type": "application/json"} if data is not None else {}),
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = resp.read().decode("utf-8")
        return json.loads(body) if body else None


def fetch_existing_titles(repo: str, *, token: str) -> set[str]:
    titles: set[str] = set()
    page = 1
    while True:
        url = f"https://api.github.com/repos/{repo}/issues?state=all&per_page=100&page={page}"
        items = _github_request("GET", url, token=token)
        if not items:
            break
        for item in items:
            if "pull_request" not in item:
                titles.add(str(item.get("title", "")).strip())
        if len(items) < 100:
            break
        page += 1
    return titles


def seed_issues(repo: str, *, token: str, dry_run: bool = False) -> int:
    existing = fetch_existing_titles(repo, token=token) if not dry_run else set()
    created_count = 0

    for idx, (title, summary) in enumerate(BACKLOG_ISSUES, start=1):
        if title in existing:
            print(f"[skip] #{idx:02d} already exists: {title}")
            continue
        body = (
            f"## Summary\n\n{summary}\n\n"
            "## Acceptance Criteria\n\n"
            "- Clean implementation aligned with `mcp==2.3.0` and `mcpforge` conventions\n"
            "- Unit and integration test coverage under `tests/`\n"
            "- Updated documentation and usage example\n"
        )
        if dry_run:
            print(f"[dry-run] Would create issue #{idx:02d}: {title}")
            continue

        created = _github_request(
            "POST",
            f"https://api.github.com/repos/{repo}/issues",
            token=token,
            payload={
                "title": title,
                "body": body,
                "labels": ["enhancement"],
            },
        )
        print(f"[created] #{created['number']}: {title} ({created['html_url']})")
        created_count += 1

    print(f"Done: created {created_count} issue(s) out of {len(BACKLOG_ISSUES)} backlog items.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed mcpforge backlog issues on GitHub.")
    parser.add_argument("--repo", default="jian-hong/mcpforge", help="owner/repo slug.")
    parser.add_argument("--dry-run", action="store_true", help="Print issues without calling POST.")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if not token and not args.dry_run:
        sys.stderr.write("Error: set GITHUB_TOKEN or GH_TOKEN, or pass --dry-run.\n")
        return 2

    try:
        return seed_issues(args.repo, token=token, dry_run=args.dry_run)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        sys.stderr.write(f"GitHub API error ({exc.code}): {detail}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
