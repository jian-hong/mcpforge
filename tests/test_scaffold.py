"""Unit tests for `mcpforge new` project scaffolding and CLI."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from pydantic import ValidationError

from mcpforge.cli import main as cli_main
from mcpforge.harness import ForgeTestHarness, validate_server_schemas
from mcpforge.inspector import load_server_object
from mcpforge.scaffold import ScaffoldConfig, scaffold_project


def test_scaffold_creates_complete_project_layout(tmp_path: Path) -> None:
    result = scaffold_project(
        ScaffoldConfig(
            project_name="billing-notes",
            description="Billing note lookup server.",
            output_dir=tmp_path,
        )
    )
    assert result.package_name == "billing_notes"
    assert result.project_dir == (tmp_path / "billing-notes").resolve()

    expected_rel = {
        "pyproject.toml",
        "README.md",
        ".gitignore",
        ".cursor/mcp.json",
        ".vscode/launch.json",
        "src/billing_notes/__init__.py",
        "src/billing_notes/tools.py",
        "src/billing_notes/resources.py",
        "src/billing_notes/prompts.py",
        "src/billing_notes/server.py",
        "tests/test_server.py",
    }
    actual_rel = {str(p.relative_to(result.project_dir)) for p in result.created_files}
    assert actual_rel == expected_rel
    for path in result.created_files:
        assert path.is_file()


def test_scaffolded_server_loads_and_passes_schema_validation(tmp_path: Path) -> None:
    result = scaffold_project(ScaffoldConfig(project_name="ops-helper", output_dir=tmp_path))
    server_py = result.project_dir / "src" / "ops_helper" / "server.py"
    server = load_server_object(str(server_py))

    schema_report = validate_server_schemas(server)
    assert schema_report.valid, schema_report.errors
    assert schema_report.tool_count == 2
    assert schema_report.resource_count == 1
    assert schema_report.resource_template_count == 1
    assert schema_report.prompt_count == 1

    harness = ForgeTestHarness(server)
    ping = harness.call_tool("ping", {"message": "alive"}).assert_ok()
    assert ping.data() == {"server": "ops-helper", "reply": "alive"}

    stats = harness.call_tool("word_stats", {"text": "alpha beta\ngamma"}).assert_ok()
    assert stats.data() == {"lines": 2, "words": 3, "chars": 16}

    manifest = harness.read_resource("config://ops-helper/manifest")
    assert manifest.data()["name"] == "ops-helper"

    note = harness.read_resource("notes://ops-helper/testing")
    assert "ForgeTestHarness" in note.text

    prompt = harness.get_prompt("review_changes", {"summary": "Refactor parser", "focus": "safety"})
    assert "safety" in prompt.text
    assert "Refactor parser" in prompt.text


@pytest.mark.parametrize(
    "bad_name",
    [
        "",
        "../escape",
        "123starts_with_digit",
        "has spaces",
        "class",
        "import",
        "slash/name",
    ],
)
def test_scaffold_rejects_invalid_names_and_keywords(tmp_path: Path, bad_name: str) -> None:
    with pytest.raises((ValidationError, ValueError)):
        ScaffoldConfig(project_name=bad_name, output_dir=tmp_path)


def test_scaffold_refuses_overwrite_without_force_and_allows_with_force(tmp_path: Path) -> None:
    cfg = ScaffoldConfig(project_name="myserver", output_dir=tmp_path)
    first = scaffold_project(cfg)
    marker = first.project_dir / "README.md"
    marker.write_text("custom content\n", encoding="utf-8")

    with pytest.raises(FileExistsError):
        scaffold_project(cfg)
    assert marker.read_text(encoding="utf-8") == "custom content\n"

    forced = scaffold_project(
        ScaffoldConfig(project_name="myserver", output_dir=tmp_path, force=True)
    )
    assert forced.project_dir == first.project_dir
    assert "# myserver" in marker.read_text(encoding="utf-8")


def test_cli_new_and_check_commands(tmp_path: Path) -> None:
    out_new = io.StringIO()
    err_new = io.StringIO()
    rc_new = cli_main(
        ["new", "ticket-bot", "-o", str(tmp_path), "-d", "Ticket triage MCP server."],
        stdout=out_new,
        stderr=err_new,
    )
    assert rc_new == 0, err_new.getvalue()
    assert "Scaffolded MCP server 'ticket-bot'" in out_new.getvalue()

    server_file = tmp_path / "ticket-bot" / "src" / "ticket_bot" / "server.py"
    out_check = io.StringIO()
    err_check = io.StringIO()
    rc_check = cli_main(["check", str(server_file)], stdout=out_check, stderr=err_check)
    assert rc_check == 0, err_check.getvalue()
    assert "Schema check passed for 'ticket-bot'" in out_check.getvalue()


def test_scaffold_generated_files_contain_no_em_dashes(tmp_path: Path) -> None:
    result = scaffold_project(ScaffoldConfig(project_name="clean-docs", output_dir=tmp_path))
    for created in result.created_files:
        text = created.read_text(encoding="utf-8")
        assert "\u2014" not in text, f"Found em dash in {created}"
        assert "\u2013" not in text, f"Found en dash in {created}"
