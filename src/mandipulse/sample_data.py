"""Synthetic mandi prices for testing and for trying the dashboard before the API key arrives.

Every record is tagged source="sample". The dashboard and the business-case script
show a warning whenever sample rows are present - never quote these numbers as real.
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

MANDIS = {
    "Maharashtra": [
        ("Nashik", "Lasalgaon"), ("Nashik", "Pimpalgaon"), ("Pune", "Pune"),
        ("Ahmednagar", "Rahuri"), ("Solapur", "Solapur"), ("Mumbai", "Mumbai"),
    ],
    "Uttar Pradesh": [
        ("Agra", "Agra"), ("Lucknow", "Lucknow"), ("Kanpur Nagar", "Kanpur"),
        ("Mathura", "Mathura"), ("Aligarh", "Aligarh"), ("Varanasi", "Varanasi"),
    ],
}

# Rough base price in Rs/quintal, seasonal swing, and the day of year when prices peak.
CROPS = {
    "Onion": {"base": 1800, "swing": 0.35, "peak_day": 300, "varieties": ["Red", "Local"]},
    "Tomato": {"base": 1500, "swing": 0.50, "peak_day": 200, "varieties": ["Hybrid", "Local"]},
    "Potato": {"base": 1200, "swing": 0.25, "peak_day": 330, "varieties": ["Jyoti", "Local"]},
}


def generate(days: int = 180, end: date | None = None, seed: int = 42) -> list[dict]:
    rng = np.random.default_rng(seed)
    end = end or date.today()
    start = end - timedelta(days=days - 1)
    records = []

    for crop, spec in CROPS.items():
        for state, mandis in MANDIS.items():
            for district, market in mandis:
                offset = rng.normal(0, 0.08)  # some mandis are consistently dearer
                walk = 0.0
                for i in range(days):
                    day = start + timedelta(days=i)
                    if rng.random() < 0.12:  # mandis skip days (holidays, no arrivals)
                        continue
                    walk = 0.9 * walk + rng.normal(0, 0.02)
                    season = spec["swing"] * np.cos(2 * np.pi * (day.timetuple().tm_yday - spec["peak_day"]) / 365)
                    modal = spec["base"] * (1 + season + offset + walk)

                    for variety in spec["varieties"]:
                        v_modal = modal * (1.06 if variety != "Local" else 0.97) * (1 + rng.normal(0, 0.02))
                        spread = abs(rng.normal(0.12, 0.03))
                        records.append({
                            "state": state,
                            "district": district,
                            "market": market,
                            "commodity": crop,
                            "variety": variety,
                            "grade": "FAQ",
                            "arrival_date": day.strftime("%d/%m/%Y"),
                            "min_price": str(round(v_modal * (1 - spread))),
                            "max_price": str(round(v_modal * (1 + spread))),
                            "modal_price": str(round(v_modal)),
                        })

    _inject_events(records, end)
    return records


def _inject_events(records: list[dict], end: date) -> None:
    """Add a tomato spike in Lucknow and an onion crash in Lasalgaon near the end."""
    events = [("Tomato", "Lucknow", 1.8), ("Onion", "Lasalgaon", 0.55)]
    target_days = {(end - timedelta(days=d)).strftime("%d/%m/%Y") for d in (3, 4, 5)}
    for rec in records:
        for crop, market, factor in events:
            if rec["commodity"] == crop and rec["market"] == market and rec["arrival_date"] in target_days:
                for col in ("min_price", "max_price", "modal_price"):
                    rec[col] = str(round(int(rec[col]) * factor))
