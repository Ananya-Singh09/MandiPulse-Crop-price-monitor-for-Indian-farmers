"""Price-spike and crash alerts using a robust z-score.

For each mandi's price series, today's price is compared with the median of the
previous `window_days` days. The spread is measured with the median absolute
deviation (MAD) instead of the standard deviation, because one earlier spike would
otherwise inflate the standard deviation and hide the next one.

An alert needs both:
  * |robust z| >= z_threshold  (unusual for this mandi), and
  * |% move vs median| >= min_pct_move  (big enough to matter to a farmer).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

SERIES_COLS = ["commodity", "state", "district", "market"]
MAD_TO_SIGMA = 0.6745


def _mad(values: np.ndarray) -> float:
    return float(np.median(np.abs(values - np.median(values))))


def score_series(
    series: pd.DataFrame,
    window_days: int = 28,
    min_history: int = 10,
    z_threshold: float = 3.5,
    min_pct_move: float = 0.20,
) -> pd.DataFrame:
    """Score one mandi's series. Needs arrival_date and modal_price columns."""
    df = series.sort_values("arrival_date").reset_index(drop=True).copy()
    prices = df.set_index("arrival_date")["modal_price"].astype(float)

    # closed="left" -> the window ends the day before, so today never judges itself.
    past = prices.rolling(f"{window_days}D", closed="left")
    median = past.median()
    mad = past.apply(_mad, raw=True)
    history = past.count()

    # Flat prices give MAD = 0; floor it at 1% of the median so the z-score stays finite.
    mad = np.maximum(mad, 0.01 * median)
    robust_z = MAD_TO_SIGMA * (prices - median) / mad
    pct_move = (prices - median) / median

    is_alert = (history >= min_history) & (robust_z.abs() >= z_threshold) & (pct_move.abs() >= min_pct_move)

    df["baseline_median"] = median.round(2).to_numpy()
    df["robust_z"] = robust_z.round(2).to_numpy()
    df["pct_vs_baseline"] = pct_move.round(4).to_numpy()
    df["is_alert"] = is_alert.fillna(False).to_numpy()
    df["direction"] = np.where(~df["is_alert"], None, np.where(df["pct_vs_baseline"] > 0, "spike", "crash"))
    return df


def find_alerts(gold: pd.DataFrame, **params) -> pd.DataFrame:
    """Run score_series on every commodity x mandi and keep only the alert rows."""
    cols = [*SERIES_COLS, "arrival_date", "modal_price", "baseline_median",
            "robust_z", "pct_vs_baseline", "direction"]
    if gold.empty:
        return pd.DataFrame(columns=cols)

    scored = [
        score_series(grp[[*SERIES_COLS, "arrival_date", "modal_price"]], **params)
        for _, grp in gold.groupby(SERIES_COLS, sort=False)
    ]
    out = pd.concat(scored, ignore_index=True)
    out = out[out["is_alert"]]
    return out[cols].sort_values("arrival_date", ascending=False).reset_index(drop=True)
