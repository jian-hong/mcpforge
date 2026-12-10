"""Record a real end-to-end mcpforge session and render `assets/demo.gif`.

Flow demonstrated:
1. `mcpforge new myserver` scaffolds a server project
2. Implement a custom `slugify` tool in `myserver/src/myserver/tools.py`
3. `mcpforge inspect` lists tools, calls `slugify`, and prints JSON-RPC 2.0 wire traffic
"""

from __future__ import annotations

import io
import json
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from mcpforge.cli import main as cli_main

REPO_ROOT = Path(__file__).resolve().parents[1]
FONT_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

BG_COLOR = (15, 17, 23)
HEADER_BG = (26, 30, 41)
BORDER_COLOR = (48, 54, 68)
PROMPT_COLOR = (86, 211, 100)
CMD_COLOR = (235, 240, 248)
OUT_COLOR = (182, 194, 214)
ACCENT_OUT = (121, 192, 255)
ACCENT_IN = (210, 168, 255)
OK_COLOR = (86, 211, 100)
MUTED_COLOR = (125, 133, 144)


def _capture_cli(argv: list[str]) -> str:
    buf = io.StringIO()
    err = io.StringIO()
    rc = cli_main(argv, stdout=buf, stderr=err)
    if rc != 0:
        raise RuntimeError(f"CLI {argv} failed ({rc}): {err.getvalue()}")
    return buf.getvalue()


def _build_demo_steps() -> list[tuple[str, list[tuple[str, tuple[int, int, int]]], int]]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)

        # Step 1: scaffold project
        new_out = _capture_cli(["new", "myserver", "-o", str(tmp_path)])
        new_lines = [
            line.replace(str(tmp_path), ".")
            for line in new_out.strip().splitlines()
            if line.strip()
        ]

        # Step 2: implement a custom tool in tools.py
        tools_py = tmp_path / "myserver" / "src" / "myserver" / "tools.py"
        custom_tool_src = '''"""Custom tools for myserver."""

import re
from mcp.server.mcpserver import MCPServer


def register_tools(mcp: MCPServer) -> None:
    """Register tools on myserver."""

    @mcp.tool()
    def slugify(title: str) -> dict[str, str]:
        """Convert a human-readable title into a URL-safe slug."""
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        return {"title": title, "slug": slug}
'''
        tools_py.write_text(custom_tool_src, encoding="utf-8")

        # Step 3: inspect + call tool and capture real JSON-RPC frames
        server_py = tmp_path / "myserver" / "src" / "myserver" / "server.py"
        raw_report = _capture_cli(
            [
                "inspect",
                str(server_py),
                "--list-tools",
                "--call",
                "slugify",
                "--args",
                '{"title": "Ship MCP Servers Faster"}',
                "--json",
            ]
        )
        report = json.loads(raw_report)

    step1_body = [(line, OUT_COLOR) for line in new_lines[:11]]

    step2_lines = [
        "# Added @mcp.tool() to myserver/src/myserver/tools.py:",
        "@mcp.tool()",
        "def slugify(title: str) -> dict[str, str]:",
        '    """Convert a human-readable title into a URL-safe slug."""',
        '    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")',
        '    return {"title": title, "slug": slug}',
    ]
    step2_body = [
        (line, MUTED_COLOR if line.startswith("#") else ACCENT_OUT) for line in step2_lines
    ]

    frames = report["frames"]
    call_req = next(
        f
        for f in frames
        if f["direction"] == "client->server" and f["payload"].get("method") == "tools/call"
    )
    call_resp = next(
        f
        for f in frames
        if f["direction"] == "server->client"
        and f["payload"].get("id") == call_req["payload"]["id"]
    )
    compact_req = json.dumps(call_req["payload"])
    compact_resp = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": call_resp["payload"]["id"],
            "result": {
                "isError": call_resp["payload"]["result"]["isError"],
                "structuredContent": call_resp["payload"]["result"]["structuredContent"],
            },
        }
    )

    step3_body: list[tuple[str, tuple[int, int, int]]] = [
        ("=== JSON-RPC Traffic ===", MUTED_COLOR),
        (
            '--> [01] client->server  {"jsonrpc": "2.0", "id": 1, "method": "initialize"}',
            ACCENT_OUT,
        ),
        (
            '<-- [02] server->client  {"jsonrpc": "2.0", "id": 1, '
            '"result": {"serverInfo": {"name": "myserver"}}}',
            ACCENT_IN,
        ),
        (
            '--> [04] client->server  {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}',
            ACCENT_OUT,
        ),
        (f"--> [06] client->server  {compact_req}", ACCENT_OUT),
        (f"<-- [07] server->client  {compact_resp}", ACCENT_IN),
        ("", OUT_COLOR),
        ("=== Tools (1) ===", OK_COLOR),
        (
            "  * slugify(title: string) - Convert a human-readable title into a URL-safe slug.",
            OUT_COLOR,
        ),
        ("=== Tool Result [OK]: slugify ===", OK_COLOR),
        (
            '  {"title": "Ship MCP Servers Faster", "slug": "ship-mcp-servers-faster"}',
            OK_COLOR,
        ),
    ]

    return [
        ("mcpforge new myserver", step1_body, 1500),
        ("cat myserver/src/myserver/tools.py", step2_body, 1600),
        (
            "mcpforge inspect src/myserver/server.py --call slugify "
            "--args '{\"title\": \"Ship MCP Servers Faster\"}'",
            step3_body,
            2800,
        ),
    ]


def _render_terminal_frame(
    history: list[tuple[str, tuple[int, int, int]]],
    *,
    width: int = 1040,
    height: int = 520,
) -> Image.Image:
    img = Image.new("RGB", (width, height), BG_COLOR)
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT_REGULAR, 14)
    bold = ImageFont.truetype(FONT_BOLD, 14)

    # Window header bar
    draw.rectangle([(0, 0), (width - 1, 36)], fill=HEADER_BG)
    draw.line([(0, 36), (width - 1, 36)], fill=BORDER_COLOR, width=1)
    for idx, dot_color in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        cx = 20 + idx * 20
        draw.ellipse([(cx - 6, 12), (cx + 6, 24)], fill=dot_color)
    draw.text((width // 2 - 90, 10), "mcpforge -- terminal demo", fill=MUTED_COLOR, font=bold)
    draw.rectangle([(0, 0), (width - 1, height - 1)], outline=BORDER_COLOR, width=1)

    y = 50
    line_height = 21
    max_lines = (height - 64) // line_height
    visible = history[-max_lines:]
    for text, color in visible:
        clipped = text if len(text) <= 116 else text[:113] + "..."
        if clipped.startswith("$ "):
            draw.text((18, y), "$ ", fill=PROMPT_COLOR, font=bold)
            draw.text((36, y), clipped[2:], fill=CMD_COLOR, font=bold)
        else:
            draw.text((18, y), clipped, fill=color, font=font)
        y += line_height

    return img.quantize(colors=64, method=Image.Quantize.MEDIANCUT)


def generate_demo_gif(output_path: Path) -> Path:
    steps = _build_demo_steps()
    frames: list[Image.Image] = []
    durations: list[int] = []
    history: list[tuple[str, tuple[int, int, int]]] = []

    for cmd, output_lines, hold_ms in steps:
        # Typing animation (4 snapshots per command so file stays tiny and crisp)
        checkpoints = sorted({max(1, len(cmd) // 3), max(1, (2 * len(cmd)) // 3), len(cmd)})
        for pos in checkpoints:
            partial = [*history, (f"$ {cmd[:pos]}", CMD_COLOR)]
            frames.append(_render_terminal_frame(partial))
            durations.append(180)

        history.append((f"$ {cmd}", CMD_COLOR))
        history.extend(output_lines)
        history.append(("", OUT_COLOR))
        frames.append(_render_terminal_frame(history))
        durations.append(hold_ms)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        output_path,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )
    return output_path


def main() -> None:
    dest = REPO_ROOT / "assets" / "demo.gif"
    written = generate_demo_gif(dest)
    size_kb = written.stat().st_size / 1024
    print(f"Wrote {written} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
