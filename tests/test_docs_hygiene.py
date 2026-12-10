"""Repository packaging, README metrics integrity, and documentation hygiene checks."""

from __future__ import annotations

import importlib.util
import json
import re
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
METRICS_PATH = REPO_ROOT / "benchmarks" / "results" / "microbench.json"


def test_pinned_mcp_sdk_version_in_pyproject() -> None:
    pyproject_data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps: list[str] = pyproject_data["project"]["dependencies"]
    mcp_specs = [dep for dep in deps if re.match(r"^mcp(?:\[.*\])?==", dep)]
    assert mcp_specs, f"Expected exact pinned `mcp==x.y.z` dependency in pyproject.toml, got {deps}"


def test_no_em_dashes_in_markdown_docs() -> None:
    md_files = sorted(REPO_ROOT.glob("*.md")) + sorted((REPO_ROOT / "docs").glob("**/*.md"))
    assert len(md_files) >= 8
    for md_file in md_files:
        content = md_file.read_text(encoding="utf-8")
        assert "\u2014" not in content, f"Found em dash in {md_file}"
        assert "\u2013" not in content, f"Found en dash in {md_file}"


def test_demo_gif_and_backlog_seeder_definitions() -> None:
    demo_gif = REPO_ROOT / "assets" / "demo.gif"
    assert demo_gif.is_file()
    assert demo_gif.stat().st_size > 1_000
    tape = REPO_ROOT / "assets" / "demo.tape"
    assert tape.is_file()

    seeder_path = REPO_ROOT / "scripts" / "seed_backlog_issues.py"
    spec = importlib.util.spec_from_file_location("_seed_backlog", seeder_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert len(mod.BACKLOG_ISSUES) == 15


def test_readme_metrics_match_committed_benchmark_file() -> None:
    assert METRICS_PATH.is_file(), "Run benchmarks/run_microbench.py to refresh metrics JSON."
    metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))["metrics"]
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    expected_snippets = {
        str(metrics["pytest_test_count"]): "pytest test count",
        f"{metrics['coverage_percent']:.2f}%": "coverage percent",
        f"{metrics['scaffold_median_ms']:.3f}": "scaffold median ms",
        f"{metrics['harness_tool_call_median_ms']:.3f}": "harness median ms",
        f"{metrics['inspect_roundtrip_median_ms']:.3f}": "inspect median ms",
    }
    for snippet, label in expected_snippets.items():
        assert snippet in readme, f"README missing committed {label}: {snippet}"


def test_benchmark_chart_exists_and_results_committed() -> None:
    chart = REPO_ROOT / "docs" / "images" / "microbench_latency.png"
    assert chart.is_file()
    assert chart.stat().st_size > 500
