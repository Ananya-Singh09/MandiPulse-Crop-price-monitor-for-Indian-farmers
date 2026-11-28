import numpy as np
import pandas as pd

from mandipulse import anomaly


def _series(prices, start="2026-09-01"):
    dates = pd.date_range(start, periods=len(prices), freq="D")
    return pd.DataFrame({
        "commodity": "Tomato", "state": "Uttar Pradesh", "district": "Lucknow", "market": "Lucknow",
        "arrival_date": dates, "modal_price": prices,
    })


def test_flags_spike_and_crash():
    rng = np.random.default_rng(0)
    prices = 1500 + rng.normal(0, 20, 40)
    prices[30] = 2400  # +60%
    prices[35] = 900   # -40%
    scored = anomaly.score_series(_series(prices))
    flagged = scored[scored["is_alert"]]
    assert list(flagged.index) == [30, 35]
    assert list(flagged["direction"]) == ["spike", "crash"]


def test_no_alert_without_enough_history():
    prices = [1500.0] * 5 + [3000.0]
    scored = anomaly.score_series(_series(prices), min_history=10)
    assert not scored["is_alert"].any()


def test_small_moves_are_ignored_even_on_flat_prices():
    prices = [1500.0] * 30 + [1600.0]  # +6.7%: unusual, but too small to matter
    scored = anomaly.score_series(_series(prices))
    assert not scored["is_alert"].any()


def test_find_alerts_on_sample_data(gold):
    alerts = anomaly.find_alerts(gold)
    # The sample generator injects a tomato spike in Lucknow and an onion crash in Lasalgaon.
    spikes = alerts[(alerts["market"] == "Lucknow") & (alerts["commodity"] == "Tomato")]
    crashes = alerts[(alerts["market"] == "Lasalgaon") & (alerts["commodity"] == "Onion")]
    assert (spikes["direction"] == "spike").any()
    assert (crashes["direction"] == "crash").any()
