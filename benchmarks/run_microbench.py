#!/usr/bin/env python3
"""Offline microbenchmarks for README latency tables (no network, no API keys).

Example:
    python benchmarks/run_microbench.py --output benchmarks/results/microbench.json
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

import anyio
from mcp.server.mcpserver import MCPServer

from mcpforge.harness import ForgeTestHarness
from mcpforge.inspector import InspectorSession
from mcpforge.scaffold import ScaffoldConfig, scaffold_project


def _bench_scaffold_ms(tmp: Path, iterations: int = 5) -> float:
    samples: list[float] = []
    for i in range(iterations):
        start = time.perf_counter()
        scaffold_project(
            ScaffoldConfig(
                project_name=f"bench-{i}",
                output_dir=tmp,
                force=True,
            )
        )
        samples.append((time.perf_counter() - start) * 1000.0)
    return float(statistics.median(samples))


def _build_bench_server() -> MCPServer:
    server = MCPServer("bench")

    @server.tool()
    def add(a: int, b: int) -> dict[str, int]:
        """Add two integers."""
        return {"sum": a + b}

    return server


def _bench_harness_call_median_ms(iterations: int = 40) -> float:
    harness = ForgeTestHarness(_build_bench_server())
    samples: list[float] = []
    for _ in range(iterations):
        start = time.perf_counter()
        harness.call_tool("add", {"a": 3, "b": 4}).assert_ok()
        samples.append((time.perf_counter() - start) * 1000.0)
    return float(statistics.median(samples))


async def _bench_inspect_roundtrip_median_ms(iterations: int = 20) -> float:
    server = _build_bench_server()
    samples: list[float] = []
    for _ in range(iterations):
        start = time.perf_counter()
        async with InspectorSession.from_server(server) as session:
            await session.list_tools()
            await session.call_tool("add", {"a": 1, "b": 2})
        samples.append((time.perf_counter() - start) * 1000.0)
    return float(statistics.median(samples))


def _collect_test_count() -> int:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-o", "addopts="],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    for line in proc.stdout.splitlines():
        stripped = line.strip()
        if stripped.endswith("tests collected") or stripped.endswith("test collected"):
            return int(stripped.split()[0])
    count = sum(1 for line in proc.stdout.splitlines() if "::test_" in line)
    if count > 0:
        return count
    raise RuntimeError(f"Could not parse pytest collection output:\n{proc.stdout}")


def _collect_coverage_percent() -> float:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-o",
            "addopts=",
            "--cov=mcpforge",
            "--cov-report=json:coverage.json",
            "-q",
        ],
        cwd=REPO_ROOT,
        check=True,
    )
    data = json.loads((REPO_ROOT / "coverage.json").read_text(encoding="utf-8"))
    return float(data["totals"]["percent_covered"])


def run_benchmarks(
    *,
    runner_note: str,
    scaffold_iterations: int = 5,
    harness_iterations: int = 40,
    inspect_iterations: int = 20,
    include_coverage: bool = True,
) -> dict[str, object]:
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        scaffold_ms = _bench_scaffold_ms(tmp_path, iterations=scaffold_iterations)
    harness_ms = _bench_harness_call_median_ms(iterations=harness_iterations)
    inspect_ms = anyio.run(
        _bench_inspect_roundtrip_median_ms,
        inspect_iterations,
    )
    test_count = _collect_test_count()
    coverage_percent = _collect_coverage_percent() if include_coverage else None

    return {
        "recorded_at": datetime.now(UTC).strftime("%Y-%m-%d"),
        "command": (
            "python benchmarks/run_microbench.py "
            f"--runner-note {runner_note!r} --output benchmarks/results/microbench.json"
        ),
        "runner_note": runner_note,
        "environment": {
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor() or "unknown",
        },
        "metrics": {
            "scaffold_median_ms": round(scaffold_ms, 3),
            "harness_tool_call_median_ms": round(harness_ms, 3),
            "inspect_roundtrip_median_ms": round(inspect_ms, 3),
            "pytest_test_count": test_count,
            "coverage_percent": round(coverage_percent, 2)
            if coverage_percent is not None
            else None,
        },
    }


def _compare_metrics(
    expected: dict[str, object],
    actual: dict[str, object],
    tol: float,
    *,
    deterministic_only: bool = False,
) -> list[str]:
    errors: list[str] = []
    exp_metrics = expected.get("metrics", {})
    act_metrics = actual.get("metrics", {})
    if not isinstance(exp_metrics, dict) or not isinstance(act_metrics, dict):
        return ["metrics objects missing or invalid"]
    latency_keys = {
        "scaffold_median_ms",
        "harness_tool_call_median_ms",
        "inspect_roundtrip_median_ms",
    }
    for key, exp_val in exp_metrics.items():
        if deterministic_only and key in latency_keys:
            continue
        if key in {"pytest_test_count"}:
            if exp_val != act_metrics.get(key):
                errors.append(f"{key}: expected {exp_val}, got {act_metrics.get(key)}")
            continue
        if key == "coverage_percent":
            act = act_metrics.get(key)
            if act is None or exp_val is None:
                continue
            if abs(float(act) - float(exp_val)) > 0.05:
                errors.append(f"{key}: expected {exp_val}, got {act}")
            continue
        act = act_metrics.get(key)
        if act is None:
            errors.append(f"{key}: missing in actual results")
            continue
        exp_f = float(exp_val)
        act_f = float(act)
        if exp_f == 0:
            if act_f != 0:
                errors.append(f"{key}: expected 0, got {act_f}")
            continue
        if abs(act_f - exp_f) / exp_f > tol:
            errors.append(f"{key}: expected {exp_f}, got {act_f} (>{tol:.0%} drift)")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Run offline mcpforge microbenchmarks.")
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "benchmarks" / "results" / "microbench.json",
        help="JSON output path.",
    )
    parser.add_argument(
        "--runner-note",
        default="ubuntu-latest GitHub Actions runner",
        help="Hardware or CI runner note stored beside results.",
    )
    parser.add_argument(
        "--verify",
        type=Path,
        help="Verify results against an existing JSON snapshot within tolerance.",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=0.35,
        help="Relative tolerance for latency metrics when using --verify (default 0.35).",
    )
    parser.add_argument(
        "--skip-coverage",
        action="store_true",
        help="Skip the coverage collection step (faster, metrics only).",
    )
    parser.add_argument(
        "--verify-deterministic-only",
        action="store_true",
        help=(
            "With --verify, only compare pytest test count and coverage "
            "(skip latency medians; shared CI runners are noisy)."
        ),
    )
    args = parser.parse_args()

    payload = run_benchmarks(
        runner_note=args.runner_note,
        include_coverage=not args.skip_coverage,
    )

    if args.verify is not None:
        expected = json.loads(args.verify.expanduser().resolve().read_text(encoding="utf-8"))
        errors = _compare_metrics(
            expected,
            payload,
            tol=args.tolerance,
            deterministic_only=args.verify_deterministic_only,
        )
        if errors:
            sys.stderr.write("Benchmark verification failed:\n")
            for err in errors:
                sys.stderr.write(f"  - {err}\n")
            return 1

    out_path = args.output.expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
