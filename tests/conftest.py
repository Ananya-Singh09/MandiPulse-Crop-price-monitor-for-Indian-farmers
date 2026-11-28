from datetime import date

import pandas as pd
import pytest

from mandipulse import sample_data, transform


@pytest.fixture(scope="session")
def raw_sample() -> pd.DataFrame:
    records = sample_data.generate(days=120, end=date(2026, 11, 1), seed=7)
    for rec in records:
        rec["_source"] = "sample"
        rec["_ingested_at"] = "2026-11-01T06:00:00+00:00"
    return pd.DataFrame(records)


@pytest.fixture(scope="session")
def silver(raw_sample) -> pd.DataFrame:
    clean, _ = transform.clean_prices(raw_sample)
    return clean


@pytest.fixture(scope="session")
def gold(silver) -> pd.DataFrame:
    return transform.build_gold(silver)


@pytest.fixture
def settings() -> dict:
    return {
        "crops": ["Onion", "Tomato", "Potato"],
        "quality": {"max_invalid_share": 0.10, "max_staleness_days": 3, "max_price_per_quintal": 100000},
    }
