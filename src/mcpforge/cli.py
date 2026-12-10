"""Command-line interface for mcpforge."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TextIO

import anyio

from mcpforge import __version__
from mcpforge.harness import validate_server_schemas
from mcpforge.inspector import InspectorReport, InspectorSession, JsonRpcFrame, load_server_object
from mcpforge.scaffold import ScaffoldConfig, scaffold_project
from mcpforge.transcript import assert_transcript_matches, save_golden_transcript


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level `mcpforge` argument parser."""
    parser = argparse.ArgumentParser(
        prog="mcpforge",
        description="Scaffold, test, and inspect Model Context Protocol (MCP) servers in Python.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"mcpforge {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # mcpforge new
    new_parser = subparsers.add_parser(
        "new",
        help="Scaffold a new MCP server project with tools, resources, prompts, and tests.",
    )
    new_parser.add_argument("name", help="Project name (e.g. myserver or billing-mcp).")
    new_parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path("."),
        help="Directory where the project folder will be created (default: current directory).",
    )
    new_parser.add_argument(
        "-d",
        "--description",
        default="Model Context Protocol server scaffolded with mcpforge.",
        help="One-line server description.",
    )
    new_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite files if the target directory already exists.",
    )

    # mcpforge inspect
    inspect_parser = subparsers.add_parser(
        "inspect",
        help="Connect to an MCP server, list/call tools, and print JSON-RPC wire traffic.",
    )
    inspect_parser.add_argument(
        "target",
        nargs="?",
        help="Python target (`path/to/server.py[:attr]` or `pkg.module[:attr]`).",
    )
    inspect_parser.add_argument(
        "--stdio",
        dest="stdio_cmd",
        help="Launch a child MCP server command over stdio instead of loading in-process.",
    )
    inspect_parser.add_argument(
        "--list-tools",
        action="store_true",
        help="List registered tools and their JSON Schemas.",
    )
    inspect_parser.add_argument(
        "--list-resources",
        action="store_true",
        help="List static resources and resource URI templates.",
    )
    inspect_parser.add_argument(
        "--list-prompts",
        action="store_true",
        help="List prompt templates.",
    )
    inspect_parser.add_argument(
        "--call",
        dest="call_tool",
        metavar="TOOL_NAME",
        help="Invoke a tool by name.",
    )
    inspect_parser.add_argument(
        "--args",
        dest="json_args",
        default="{}",
        help="JSON object of arguments for --call or --get-prompt (default: '{}').",
    )
    inspect_parser.add_argument(
        "--read-resource",
        metavar="URI",
        help="Read a resource by URI.",
    )
    inspect_parser.add_argument(
        "--get-prompt",
        metavar="PROMPT_NAME",
        help="Render a prompt by name.",
    )
    inspect_parser.add_argument(
        "--no-trace",
        action="store_true",
        help="Suppress printing raw JSON-RPC 2.0 wire frames.",
    )
    inspect_parser.add_argument(
        "--json",
        dest="json_output",
        action="store_true",
        help="Emit the complete inspection report + JSON-RPC trace as a single JSON document.",
    )
    inspect_parser.add_argument(
        "--golden-save",
        type=Path,
        metavar="PATH",
        help="Write a golden JSON-RPC transcript fixture from this inspect run.",
    )
    inspect_parser.add_argument(
        "--golden-assert",
        type=Path,
        metavar="PATH",
        help="Assert this inspect run matches a golden JSON-RPC transcript fixture.",
    )

    # mcpforge check
    check_parser = subparsers.add_parser(
        "check",
        help="Validate tool names, descriptions, and JSON Schemas for an MCP server.",
    )
    check_parser.add_argument(
        "target",
        help="Python target (`path/to/server.py[:attr]` or `pkg.module[:attr]`).",
    )

    # mcpforge demo-db
    db_parser = subparsers.add_parser(
        "demo-db",
        help="Create a deterministic toy SQLite database for the SQLite example server.",
    )
    db_parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        default=Path("toy_store.db"),
        help="Destination SQLite file path (default: ./toy_store.db).",
    )
    db_parser.add_argument(
        "--no-overwrite",
        action="store_true",
        help="Fail if the target SQLite file already exists.",
    )

    return parser


def _parse_json_object(raw: str, *, flag_name: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON passed to {flag_name}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError(f"{flag_name} must decode to a JSON object, got {type(parsed).__name__}.")
    return parsed


def _handle_new(args: argparse.Namespace, out: TextIO) -> int:
    config = ScaffoldConfig(
        project_name=args.name,
        description=args.description,
        output_dir=args.output_dir,
        force=args.force,
    )
    result = scaffold_project(config)
    rel_files = [str(path.relative_to(result.project_dir)) for path in result.created_files]
    out.write(f"Scaffolded MCP server '{result.project_name}' at {result.project_dir}\n")
    for rel in rel_files:
        out.write(f"  + {rel}\n")
    out.write(
        "\nNext steps:\n"
        f"  cd {result.project_name}\n"
        f"  mcpforge inspect src/{result.package_name}/server.py --list-tools\n"
    )
    return 0


async def _run_inspect_async(
    args: argparse.Namespace,
    *,
    live_frame_printer: Any,
) -> InspectorReport:
    parsed_args = _parse_json_object(args.json_args, flag_name="--args")

    if bool(args.target) == bool(args.stdio_cmd):
        raise ValueError("Specify exactly one of positional TARGET or --stdio COMMAND.")

    if args.stdio_cmd:
        session = InspectorSession.from_stdio(args.stdio_cmd, on_frame=live_frame_printer)
    else:
        server = load_server_object(args.target)
        session = InspectorSession.from_server(
            server,
            target=args.target,
            on_frame=live_frame_printer,
        )

    want_default_list = not any(
        [
            args.list_tools,
            args.list_resources,
            args.list_prompts,
            args.call_tool,
            args.read_resource,
            args.get_prompt,
        ]
    )

    tools: list[dict[str, Any]] = []
    resources: list[dict[str, Any]] = []
    templates: list[dict[str, Any]] = []
    prompts: list[dict[str, Any]] = []
    call_result: dict[str, Any] | None = None
    resource_result: dict[str, Any] | None = None
    prompt_result: dict[str, Any] | None = None

    async with session:
        if args.list_tools or want_default_list:
            tools = await session.list_tools()
        if args.list_resources:
            resources, templates = await session.list_resources()
        if args.list_prompts:
            prompts = await session.list_prompts()
        if args.call_tool:
            call_result = await session.call_tool(args.call_tool, parsed_args)
        if args.read_resource:
            resource_result = await session.read_resource(args.read_resource)
        if args.get_prompt:
            str_args = {k: str(v) for k, v in parsed_args.items()}
            prompt_result = await session.get_prompt(args.get_prompt, str_args)

    return session.build_report(
        tools=tools,
        resources=resources,
        resource_templates=templates,
        prompts=prompts,
        call_result=call_result,
        resource_result=resource_result,
        prompt_result=prompt_result,
    )


def _handle_inspect(args: argparse.Namespace, out: TextIO) -> int:
    stream_trace = not args.no_trace and not args.json_output

    def _print_frame(frame: JsonRpcFrame) -> None:
        if stream_trace:
            out.write(frame.format_pretty() + "\n")

    if stream_trace:
        out.write("=== JSON-RPC Traffic ===\n")

    report = anyio.run(lambda: _run_inspect_async(args, live_frame_printer=_print_frame))

    if args.golden_save:
        save_golden_transcript(args.golden_save, report)
        if not args.json_output:
            out.write(f"Saved golden transcript to {args.golden_save}\n")
    if args.golden_assert:
        assert_transcript_matches(args.golden_assert, report)

    if args.json_output:
        out.write(json.dumps(report.model_dump(), indent=2) + "\n")
    else:
        _render_human_report(report, out=out)

    if report.call_result and report.call_result.get("isError"):
        return 1
    return 0


def _render_human_report(report: InspectorReport, *, out: TextIO) -> None:
    if report.tools:
        out.write(f"\n=== Tools ({len(report.tools)}) ===\n")
        for tool in report.tools:
            req = set(tool["inputSchema"].get("required", []))
            props = tool["inputSchema"].get("properties", {})
            sig_parts = [
                f"{k}{'' if k in req else '?'}: {v.get('type', 'any')}" for k, v in props.items()
            ]
            sig = ", ".join(sig_parts)
            desc = f" - {tool['description']}" if tool["description"] else ""
            out.write(f"  * {tool['name']}({sig}){desc}\n")

    if report.resources or report.resource_templates:
        total_res = len(report.resources) + len(report.resource_templates)
        out.write(f"\n=== Resources ({total_res}) ===\n")
        for res in report.resources:
            out.write(f"  * {res['uri']} ({res.get('mimeType') or 'unknown'})\n")
        for tmpl in report.resource_templates:
            out.write(f"  * {tmpl['uriTemplate']} [template]\n")

    if report.prompts:
        out.write(f"\n=== Prompts ({len(report.prompts)}) ===\n")
        for prompt in report.prompts:
            arg_names = ", ".join(a["name"] for a in prompt["arguments"])
            out.write(f"  * {prompt['name']}({arg_names}) - {prompt['description']}\n")

    if report.call_result is not None:
        status = "ERROR" if report.call_result.get("isError") else "OK"
        out.write(f"\n=== Tool Result [{status}]: {report.call_result['tool']} ===\n")
        if report.call_result.get("structuredContent") is not None:
            out.write(json.dumps(report.call_result["structuredContent"], indent=2) + "\n")
        else:
            for block in report.call_result.get("content", []):
                out.write(f"{block}\n")

    if report.resource_result is not None:
        out.write("\n=== Resource Contents ===\n")
        out.write(json.dumps(report.resource_result, indent=2) + "\n")

    if report.prompt_result is not None:
        out.write("\n=== Prompt Messages ===\n")
        out.write(json.dumps(report.prompt_result, indent=2) + "\n")


def _handle_check(args: argparse.Namespace, out: TextIO) -> int:
    server = load_server_object(args.target)
    report = validate_server_schemas(server)
    if report.valid:
        out.write(
            f"Schema check passed for '{server.name}': "
            f"{report.tool_count} tool(s), "
            f"{report.resource_count} resource(s), "
            f"{report.resource_template_count} template(s), "
            f"{report.prompt_count} prompt(s).\n"
        )
        return 0
    out.write(f"Schema check failed for '{server.name}':\n")
    for err in report.errors:
        out.write(f"  - {err}\n")
    return 1


def _handle_demo_db(args: argparse.Namespace, out: TextIO) -> int:
    from mcpforge.examples.sqlite_server import seed_toy_sqlite_db

    created = seed_toy_sqlite_db(args.path, overwrite=not args.no_overwrite)
    out.write(f"Created toy SQLite database at {created}\n")
    out.write(
        "Try inspecting it over stdio:\n"
        f'  mcpforge inspect --stdio "{sys.executable} -m mcpforge.examples.sqlite_server '
        f'--db {created}" --list-tools\n'
    )
    return 0


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """CLI entry point returning a POSIX exit status."""
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        if args.command == "new":
            return _handle_new(args, out)
        if args.command == "inspect":
            return _handle_inspect(args, out)
        if args.command == "check":
            return _handle_check(args, out)
        if args.command == "demo-db":
            return _handle_demo_db(args, out)
        parser.error(f"Unhandled command: {args.command}")
    except Exception as exc:
        err.write(f"mcpforge error: {exc}\n")
        return 2
    return 0


def cli_entrypoint() -> None:
    """Console script wrapper raising SystemExit."""
    raise SystemExit(main())


if __name__ == "__main__":
    cli_entrypoint()
