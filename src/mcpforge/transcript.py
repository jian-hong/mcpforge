"""Golden JSON-RPC transcript capture and regression assertions for inspector runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from mcpforge.inspector import InspectorReport

GOLDEN_VERSION = "1"


class GoldenTranscript(BaseModel):
    """Stable, comparable snapshot of JSON-RPC frames from an inspector session."""

    version: str = GOLDEN_VERSION
    target: str
    transport: str
    frames: list[dict[str, Any]] = Field(default_factory=list)

    def normalized_frames(self) -> list[dict[str, Any]]:
        """Return frames with timing fields removed for deterministic comparison."""
        return [normalize_frame_payload(frame) for frame in self.frames]


def normalize_frame_payload(frame: dict[str, Any]) -> dict[str, Any]:
    """Strip non-deterministic timing while preserving JSON-RPC semantics."""
    cleaned = dict(frame)
    cleaned.pop("elapsed_ms", None)
    cleaned.pop("seq", None)
    payload = dict(cleaned.get("payload", {}))
    # Server initialize responses may include SDK version strings; keep as recorded.
    cleaned["payload"] = payload
    cleaned["direction"] = frame.get("direction")
    return cleaned


def transcript_from_report(report: InspectorReport) -> GoldenTranscript:
    """Build a golden transcript from a completed inspector report."""
    return GoldenTranscript(
        target=report.target,
        transport=report.transport,
        frames=[frame.model_dump() for frame in report.frames],
    )


def save_golden_transcript(path: Path | str, report: InspectorReport) -> Path:
    """Write a golden transcript JSON file."""
    dest = Path(path).expanduser().resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    golden = transcript_from_report(report)
    dest.write_text(
        json.dumps(golden.model_dump(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return dest


def load_golden_transcript(path: Path | str) -> GoldenTranscript:
    """Load a golden transcript from disk."""
    data = json.loads(Path(path).expanduser().resolve().read_text(encoding="utf-8"))
    return GoldenTranscript.model_validate(data)


def assert_transcript_matches(
    expected_path: Path | str,
    report: InspectorReport,
    *,
    max_frame_count_delta: int = 0,
) -> None:
    """Assert that an inspector report matches a stored golden transcript."""
    expected = load_golden_transcript(expected_path)
    actual = transcript_from_report(report)

    if actual.target != expected.target:
        raise AssertionError(
            f"Golden target mismatch: expected {expected.target!r}, got {actual.target!r}"
        )
    if actual.transport != expected.transport:
        raise AssertionError(
            f"Golden transport mismatch: expected {expected.transport!r}, got {actual.transport!r}"
        )

    exp_frames = expected.normalized_frames()
    act_frames = actual.normalized_frames()
    if abs(len(act_frames) - len(exp_frames)) > max_frame_count_delta:
        raise AssertionError(
            f"Golden frame count mismatch: expected {len(exp_frames)}, got {len(act_frames)}"
        )
    compare_len = min(len(exp_frames), len(act_frames))
    for idx in range(compare_len):
        if exp_frames[idx] != act_frames[idx]:
            raise AssertionError(
                f"Golden frame #{idx + 1} mismatch.\n"
                f"Expected: {json.dumps(exp_frames[idx], indent=2)}\n"
                f"Actual:   {json.dumps(act_frames[idx], indent=2)}"
            )


__all__ = [
    "GoldenTranscript",
    "assert_transcript_matches",
    "load_golden_transcript",
    "normalize_frame_payload",
    "save_golden_transcript",
    "transcript_from_report",
]
