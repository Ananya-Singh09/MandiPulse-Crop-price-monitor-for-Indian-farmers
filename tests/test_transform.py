import pandas as pd

from mandipulse import transform


def _row(**overrides):
    row = {
        "state": "Uttar Pradesh", "district": "Agra", "market": "Agra", "commodity": "Onion",
        "variety": "Red", "grade": "FAQ", "arrival_date": "15/10/2026",
        "min_price": "1500", "max_price": "2000", "modal_price": "1800",
        "_source": "api", "_ingested_at": "2026-10-15T06:00:00+00:00",
    }
    row.update(overrides)
    return row


def test_handles_capitalised_and_agmarknet_headers():
    raw = pd.DataFrame([{
        "State": "Maharashtra", "District Name": "Nashik", "Market Name": "Lasalgaon",
        "Commodity": "onion", "Variety": "Red", "Grade": "FAQ", "Price Date": "01/10/2026",
        "Min Price (Rs./Quintal)": "1,200", "Max Price (Rs./Quintal)": "1,600",
        "Modal Price (Rs./Quintal)": "1,450",
    }])
    silver, rejected = transform.clean_prices(raw)
    assert rejected.empty
    row = silver.iloc[0]
    assert row["market"] == "Lasalgaon"
    assert row["commodity"] == "Onion"
    assert row["modal_price"] == 1450
    assert row["arrival_date"] == pd.Timestamp("2026-10-01")


def test_rejects_bad_rows_with_reasons():
    raw = pd.DataFrame([
        _row(),
        _row(market="Mathura", min_price="2500"),            # min above max
        _row(market="Kanpur", modal_price="2500"),           # modal outside range
        _row(market="Lucknow", modal_price="0", min_price="0"),
        _row(market="Aligarh", arrival_date="not a date"),
        _row(market=""),                                     # missing market
    ])
    silver, rejected = transform.clean_prices(raw)
    assert len(silver) == 1
    assert set(rejected["reject_reason"]) == {
        "min_above_max", "modal_outside_range", "non_positive_price", "bad_date", "missing_location_or_crop",
    }


def test_duplicates_keep_latest_ingest():
    raw = pd.DataFrame([
        _row(modal_price="1700", _ingested_at="2026-10-15T06:00:00+00:00"),
        _row(modal_price="1800", _ingested_at="2026-10-15T09:00:00+00:00"),
    ])
    silver, _ = transform.clean_prices(raw)
    assert len(silver) == 1
    assert silver.iloc[0]["modal_price"] == 1800


def test_state_filled_from_request_when_missing():
    raw = pd.DataFrame([_row(state=None, _request_state="Uttar Pradesh")])
    silver, _ = transform.clean_prices(raw)
    assert silver.iloc[0]["state"] == "Uttar Pradesh"


def test_gold_has_one_row_per_mandi_day(gold):
    keys = ["arrival_date", "commodity", "state", "district", "market"]
    assert not gold.duplicated(subset=keys).any()
    assert (gold["n_varieties"] >= 1).all()


def test_gold_median_across_varieties():
    raw = pd.DataFrame([
        _row(variety="Red", min_price="1000", max_price="3000", modal_price="1600"),
        _row(variety="Local", min_price="1000", max_price="3000", modal_price="2000"),
    ])
    silver, _ = transform.clean_prices(raw)
    gold = transform.build_gold(silver)
    assert len(gold) == 1
    assert gold.iloc[0]["modal_price"] == 1800
    assert gold.iloc[0]["n_varieties"] == 2


def test_rolling_average_uses_calendar_days():
    raw = pd.DataFrame([
        _row(arrival_date="01/10/2026", modal_price="1600"),
        _row(arrival_date="20/10/2026", modal_price="1900"),  # 19 days later
    ])
    silver, _ = transform.clean_prices(raw)
    gold = transform.build_gold(silver)
    # The first price is outside the 7-day window, so it must not drag the average down.
    assert gold.iloc[-1]["modal_7d_avg"] == 1900
    assert gold.iloc[-1]["week_start"].weekday() == 0
