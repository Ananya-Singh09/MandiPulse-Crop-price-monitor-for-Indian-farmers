import pandas as pd
import pytest

from mandipulse import quality


def _by_name(results):
    return {r.name: r for r in results}


def test_sample_data_passes(raw_sample, silver, settings):
    rejected = pd.DataFrame({"reject_reason": []})
    results = quality.run_checks(len(raw_sample), silver, rejected, settings, today=pd.Timestamp("2026-11-01"))
    quality.raise_on_errors(results)  # should not raise
    assert _by_name(results)["freshness"].passed


def test_empty_silver_fails(settings):
    empty = pd.DataFrame(columns=["arrival_date", "state", "district", "market", "commodity", "variety", "grade"])
    results = quality.run_checks(100, empty, pd.DataFrame({"reject_reason": ["bad_date"] * 100}), settings)
    with pytest.raises(quality.QualityError):
        quality.raise_on_errors(results)


def test_too_many_rejects_fails(silver, settings):
    rejected = pd.DataFrame({"reject_reason": ["missing_price"] * 500})
    results = quality.run_checks(1000, silver, rejected, settings)
    assert not _by_name(results)["invalid_share"].passed


def test_stale_data_only_warns(raw_sample, silver, settings):
    rejected = pd.DataFrame({"reject_reason": []})
    results = quality.run_checks(len(raw_sample), silver, rejected, settings, today=pd.Timestamp("2026-12-31"))
    fresh = _by_name(results)["freshness"]
    assert not fresh.passed and fresh.severity == "warn"
    quality.raise_on_errors(results)  # warnings don't stop the run
