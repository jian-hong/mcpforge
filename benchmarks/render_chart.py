#!/usr/bin/env python3
"""Render benchmark latency chart from committed JSON results (matplotlib)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO_ROOT = Path(__file__).resolve().parents[1]


def render_chart(metrics_path: Path, output_path: Path) -> Path:
    payload = json.loads(metrics_path.read_text(encoding="utf-8"))
    metrics = payload["metrics"]
    labels = [
        "scaffold_median_ms",
        "harness_tool_call_median_ms",
        "inspect_roundtrip_median_ms",
    ]
    values = [float(metrics[key]) for key in labels]
    pretty_labels = [
        "Scaffold project",
        "Harness tool call",
        "Inspector round-trip",
    ]

    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar(pretty_labels, values, color=["#4C78A8", "#59A14F", "#E15759"])
    ax.set_ylabel("Median latency (ms)")
    ax.set_title(
        "mcpforge offline microbenchmarks\n"
        f"{payload.get('recorded_at', '')} | {payload.get('runner_note', '')}"
    )
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    for bar, value in zip(bars, values, strict=True):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height(),
            f"{value:.2f} ms",
            ha="center",
            va="bottom",
            fontsize=9,
        )
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=144)
    plt.close(fig)
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        type=Path,
        default=REPO_ROOT / "benchmarks" / "results" / "microbench.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "docs" / "images" / "microbench_latency.png",
    )
    args = parser.parse_args()
    out = render_chart(args.input, args.output)
    print(f"Wrote chart to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
