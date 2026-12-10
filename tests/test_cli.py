"""CLI integration tests for mcpforge commands."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from mcpforge.cli import main as cli_main


def test_cli_version_flag() -> None:
    err = io.StringIO()
    with pytest.raises(SystemExit) as exc:
        cli_main(["--version"], stderr=err)
    assert exc.value.code == 0


def test_cli_demo_db_command(tmp_path: Path) -> None:
    db_path = tmp_path / "store.db"
    out = io.StringIO()
    err = io.StringIO()
    rc = cli_main(["demo-db", str(db_path)], stdout=out, stderr=err)
    assert rc == 0, err.getvalue()
    assert db_path.is_file()
    assert "Created toy SQLite database" in out.getvalue()


def test_cli_demo_db_no_overwrite_guard(tmp_path: Path) -> None:
    db_path = tmp_path / "store.db"
    cli_main(["demo-db", str(db_path)], stdout=io.StringIO(), stderr=io.StringIO())
    err = io.StringIO()
    rc = cli_main(
        ["demo-db", str(db_path), "--no-overwrite"],
        stdout=io.StringIO(),
        stderr=err,
    )
    assert rc == 2
    assert "error" in err.getvalue().lower()


def test_cli_parse_json_args_errors() -> None:
    err = io.StringIO()
    rc = cli_main(
        ["inspect", "does-not-matter", "--call", "x", "--args", "not-json"],
        stdout=io.StringIO(),
        stderr=err,
    )
    assert rc == 2
    assert "Invalid JSON" in err.getvalue()


def test_cli_inspect_requires_target_or_stdio(tmp_path: Path) -> None:
    err = io.StringIO()
    rc = cli_main(["inspect"], stdout=io.StringIO(), stderr=err)
    assert rc == 2


def test_cli_inspect_list_resources_and_prompts(tmp_path: Path) -> None:
    from mcpforge.scaffold import ScaffoldConfig, scaffold_project

    proj = scaffold_project(ScaffoldConfig(project_name="cli-proj", output_dir=tmp_path))
    server_py = proj.project_dir / "src" / "cli_proj" / "server.py"
    out = io.StringIO()
    err = io.StringIO()
    rc = cli_main(
        [
            "inspect",
            str(server_py),
            "--list-resources",
            "--list-prompts",
            "--no-trace",
        ],
        stdout=out,
        stderr=err,
    )
    assert rc == 0, err.getvalue()
    text = out.getvalue()
    assert "Resources" in text
    assert "Prompts" in text


def test_cli_inspect_golden_save_and_assert(tmp_path: Path) -> None:
    from mcpforge.scaffold import ScaffoldConfig, scaffold_project

    proj = scaffold_project(ScaffoldConfig(project_name="golden-cli", output_dir=tmp_path))
    server_py = proj.project_dir / "src" / "golden_cli" / "server.py"
    golden_path = tmp_path / "ping.golden.json"

    err = io.StringIO()
    rc = cli_main(
        [
            "inspect",
            str(server_py),
            "--call",
            "ping",
            "--args",
            '{"message": "golden"}',
            "--golden-save",
            str(golden_path),
            "--no-trace",
        ],
        stdout=io.StringIO(),
        stderr=err,
    )
    assert rc == 0, err.getvalue()
    assert golden_path.is_file()

    rc2 = cli_main(
        [
            "inspect",
            str(server_py),
            "--call",
            "ping",
            "--args",
            '{"message": "golden"}',
            "--golden-assert",
            str(golden_path),
            "--no-trace",
        ],
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )
    assert rc2 == 0


def test_cli_check_failure_reports_errors(tmp_path: Path) -> None:
    bad = tmp_path / "bad_server.py"
    bad.write_text(
        "from mcp.server.mcpserver import MCPServer\n"
        "mcp = MCPServer('x')\n"
        "@mcp.tool()\n"
        "def broken() -> int:\n"
        "    return 1\n",
        encoding="utf-8",
    )
    out = io.StringIO()
    err = io.StringIO()
    rc = cli_main(["check", str(bad)], stdout=out, stderr=err)
    assert rc == 1
    assert "Schema check failed" in out.getvalue()


def test_cli_inspect_json_output(tmp_path: Path) -> None:
    from mcpforge.scaffold import ScaffoldConfig, scaffold_project

    proj = scaffold_project(ScaffoldConfig(project_name="json-out", output_dir=tmp_path))
    server_py = proj.project_dir / "src" / "json_out" / "server.py"
    out = io.StringIO()
    rc = cli_main(
        [
            "inspect",
            str(server_py),
            "--list-tools",
            "--json",
        ],
        stdout=out,
        stderr=io.StringIO(),
    )
    assert rc == 0
    payload = json.loads(out.getvalue())
    assert payload["transport"] == "in-memory"
    assert len(payload["frames"]) >= 4


def test_main_module_entrypoint() -> None:
    import subprocess
    import sys

    proc = subprocess.run(
        [sys.executable, "-m", "mcpforge", "--version"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
    assert "mcpforge" in proc.stdout
