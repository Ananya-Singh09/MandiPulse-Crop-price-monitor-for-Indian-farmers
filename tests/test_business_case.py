import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "business_case"))
from compute_uplift import compute  # noqa: E402


def test_net_gain_subtracts_transport():
    dates = pd.date_range("2026-10-01", periods=7, freq="D")
    gold = pd.concat([
        pd.DataFrame({"commodity": "Onion", "state": "Uttar Pradesh", "market": "Mathura",
                      "arrival_date": dates, "modal_price": 1500.0}),
        pd.DataFrame({"commodity": "Onion", "state": "Uttar Pradesh", "market": "Agra",
                      "arrival_date": dates, "modal_price": 1700.0}),
    ])
    distances = pd.DataFrame({"home_market": ["Mathura"], "market": ["Agra"], "distance_km": [60]})

    table = compute(gold, distances, "Onion", "Uttar Pradesh", "Mathura",
                    days=7, cost_per_km=1.0, charges_pct=0.0)

    row = table.iloc[0]
    assert row["price_gap"] == 200
    assert row["transport_cost"] == 60
    assert row["net_gain_per_qtl"] == 140
