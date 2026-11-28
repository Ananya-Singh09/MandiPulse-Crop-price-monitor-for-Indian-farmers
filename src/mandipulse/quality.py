"""Data-quality checks run on every build.

"error" checks stop the pipeline so bad data never reaches the dashboard.
"warn" checks are logged and saved in the report but let the run continue.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

from .transform import KEY_COLS


class QualityError(Exception):
    pass


@dataclass
class CheckResult:
    name: str
    passed: bool
    severity: str  # "error" or "warn"
    detail: str


def run_checks(
    raw_count: int,
    silver: pd.DataFrame,
    rejected: pd.DataFrame,
    settings: dict,
    today: pd.Timestamp | None = None,
) -> list[CheckResult]:
    q = settings.get("quality", {})
    max_invalid = q.get("max_invalid_share", 0.10)
    max_stale = q.get("max_staleness_days", 3)
    today = (today or pd.Timestamp.now()).normalize()
    results: list[CheckResult] = []

    results.append(CheckResult("raw_not_empty", raw_count > 0, "error", f"{raw_count} raw rows"))
    results.append(CheckResult("silver_not_empty", len(silver) > 0, "error", f"{len(silver)} clean rows"))

    share = len(rejected) / raw_count if raw_count else 0.0
    top = rejected["reject_reason"].value_counts().head(3).to_dict() if len(rejected) else {}
    results.append(CheckResult(
        "invalid_share",
        share <= max_invalid,
        "error",
        f"{share:.1%} rejected (limit {max_invalid:.0%}); top reasons: {top}",
    ))

    dupes = int(silver.duplicated(subset=KEY_COLS).sum()) if len(silver) else 0
    results.append(CheckResult("unique_keys", dupes == 0, "error", f"{dupes} duplicate keys"))

    if len(silver):
        newest = silver["arrival_date"].max()
        age = (today - newest).days
        results.append(CheckResult(
            "freshness", age <= max_stale, "warn", f"newest price {newest.date()} ({age} days old)"
        ))

        found = set(silver["commodity"].unique())
        missing = [c for c in settings.get("crops", []) if c.title() not in found]
        results.append(CheckResult("crop_coverage", not missing, "warn", f"missing crops: {missing or 'none'}"))

    return results


def save_report(results: list[CheckResult], out_dir: Path) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = out_dir / f"quality_{stamp}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump([asdict(r) for r in results], f, indent=2)
    return path


def raise_on_errors(results: list[CheckResult]) -> None:
    failed = [r for r in results if r.severity == "error" and not r.passed]
    if failed:
        lines = "; ".join(f"{r.name}: {r.detail}" for r in failed)
        raise QualityError(f"Quality checks failed - {lines}")
