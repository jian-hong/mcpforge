"""Repository packaging and documentation hygiene checks."""

from __future__ import annotations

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
    assert md_files, "Expected at least README.md at repository root"
    for md_file in md_files:
        content = md_file.read_text(encoding="utf-8")
        assert "\u2014" not in content, f"Found em dash in {md_file}"
        assert "\u2013" not in content, f"Found en dash in {md_file}"
