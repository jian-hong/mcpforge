"""Repository packaging, demo artifact, and documentation hygiene checks."""

from __future__ import annotations

import importlib.util
import re
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_pinned_mcp_sdk_version_in_pyproject() -> None:
    pyproject_data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps: list[str] = pyproject_data["project"]["dependencies"]
    mcp_specs = [dep for dep in deps if re.match(r"^mcp(?:\[.*\])?==", dep)]
    assert mcp_specs, f"Expected exact pinned `mcp==x.y.z` dependency in pyproject.toml, got {deps}"


def test_no_em_dashes_in_markdown_docs() -> None:
    md_files = sorted(REPO_ROOT.glob("*.md")) + sorted((REPO_ROOT / "docs").glob("**/*.md"))
    assert len(md_files) >= 4
    for md_file in md_files:
        content = md_file.read_text(encoding="utf-8")
        assert "\u2014" not in content, f"Found em dash in {md_file}"
        assert "\u2013" not in content, f"Found en dash in {md_file}"


def test_demo_gif_and_backlog_seeder_definitions() -> None:
    demo_gif = REPO_ROOT / "assets" / "demo.gif"
    assert demo_gif.is_file()
    assert demo_gif.stat().st_size > 1_000

    seeder_path = REPO_ROOT / "scripts" / "seed_backlog_issues.py"
    spec = importlib.util.spec_from_file_location("_seed_backlog", seeder_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    issues = mod.BACKLOG_ISSUES
    assert len(issues) == 15
    for title, summary in issues:
        assert title.strip()
        assert summary.strip()
        assert "\u2014" not in title and "\u2014" not in summary
