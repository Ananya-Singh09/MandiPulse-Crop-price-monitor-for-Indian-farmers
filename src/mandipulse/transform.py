"""Transform: bronze (raw) -> silver (clean, typed, deduplicated) -> gold (crop x mandi x day)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

KEY_COLS = ["arrival_date", "state", "district", "market", "commodity", "variety", "grade"]
PRICE_COLS = ["min_price", "max_price", "modal_price"]
TEXT_COLS = ["state", "district", "market", "commodity", "variety", "grade"]
SERIES_COLS = ["commodity", "state", "district", "market"]

# Header variants seen in data.gov.in resources and Agmarknet CSV downloads,
# after _clean_col() has lower-cased them and stripped units like "(Rs./Quintal)".
COLUMN_ALIASES = {
    "state_name": "state",
    "district_name": "district",
    "market_name": "market",
    "commodity_name": "commodity",
    "price_date": "arrival_date",
    "reported_date": "arrival_date",
    "date": "arrival_date",
    "min": "min_price",
    "max": "max_price",
    "modal": "modal_price",
    "model_price": "modal_price",
}


def _clean_col(name: str) -> str:
    name = re.sub(r"\(.*?\)", "", str(name)).strip().lower()
    name = re.sub(r"[^a-z0-9]+", "_", name).strip("_")
    return COLUMN_ALIASES.get(name, name)


def read_bronze(bronze_dir: Path) -> pd.DataFrame:
    rows = []
    for path in sorted(Path(bronze_dir).rglob("*.jsonl")):
        with open(path, encoding="utf-8") as f:
            rows.extend(json.loads(line) for line in f if line.strip())
    return pd.DataFrame(rows)


def standardise_columns(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    meta = {c: c.lstrip("_") for c in df.columns if str(c).startswith("_")}
    df = df.rename(columns=meta)
    df = df.rename(columns={c: _clean_col(c) for c in df.columns if c not in meta.values()})
    # If two raw columns map to the same name, keep the first non-null value.
    if df.columns.duplicated().any():
        df = df.T.groupby(level=0, sort=False).first().T
    return df


def _parse_dates(values: pd.Series) -> pd.Series:
    values = values.astype("string").str.strip()
    parsed = pd.to_datetime(values, format="%d/%m/%Y", errors="coerce")
    missing = parsed.isna() & values.notna()
    if missing.any():
        parsed[missing] = pd.to_datetime(values[missing], format="mixed", dayfirst=True, errors="coerce")
    return parsed.dt.normalize()


def _parse_price(values: pd.Series) -> pd.Series:
    cleaned = values.astype("string").str.replace(",", "", regex=False).str.strip()
    return pd.to_numeric(cleaned, errors="coerce").astype("float64")


def clean_prices(raw: pd.DataFrame, max_price: float = 100_000) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (silver, rejected). Rejected rows keep a reject_reason column."""
    df = standardise_columns(raw)

    for col in TEXT_COLS + ["arrival_date"] + PRICE_COLS:
        if col not in df.columns:
            df[col] = pd.NA
    if "request_state" in df.columns:
        df["state"] = df["state"].fillna(df["request_state"])
    for col in ("source", "ingested_at"):
        if col not in df.columns:
            df[col] = pd.NA

    for col in TEXT_COLS:
        s = df[col].astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
        s = s.mask(s == "")
        df[col] = s.str.title() if col in ("state", "district", "market", "commodity") else s
    df["variety"] = df["variety"].fillna("NA")
    df["grade"] = df["grade"].fillna("NA")
    df["district"] = df["district"].fillna("NA")

    df["arrival_date"] = _parse_dates(df["arrival_date"])
    for col in PRICE_COLS:
        df[col] = _parse_price(df[col])
    df["ingested_at"] = pd.to_datetime(df["ingested_at"], errors="coerce", utc=True)

    today = pd.Timestamp.now().normalize()
    reason = pd.Series(pd.NA, index=df.index, dtype="string")
    checks = [
        (df[["state", "market", "commodity"]].isna().any(axis=1), "missing_location_or_crop"),
        (df["arrival_date"].isna(), "bad_date"),
        (df["arrival_date"] > today + pd.Timedelta(days=1), "future_date"),
        (df[PRICE_COLS].isna().any(axis=1), "missing_price"),
        ((df[PRICE_COLS] <= 0).any(axis=1), "non_positive_price"),
        (df["min_price"] > df["max_price"], "min_above_max"),
        ((df["modal_price"] < df["min_price"]) | (df["modal_price"] > df["max_price"]), "modal_outside_range"),
        (df["modal_price"] > max_price, "price_above_cap"),
    ]
    for mask, label in checks:
        reason = reason.mask(reason.isna() & mask.fillna(False), label)

    rejected = df[reason.notna()].assign(reject_reason=reason[reason.notna()])
    silver = df[reason.isna()]

    # The same price can arrive twice (daily re-runs, CSV backfill overlapping the API).
    silver = (
        silver.sort_values("ingested_at", na_position="first")
        .drop_duplicates(subset=KEY_COLS, keep="last")
        .sort_values(KEY_COLS)
        .reset_index(drop=True)
    )
    silver = silver[KEY_COLS + PRICE_COLS + ["source", "ingested_at"]]
    return silver, rejected.reset_index(drop=True)


def build_gold(silver: pd.DataFrame) -> pd.DataFrame:
    """One row per commodity x mandi x day.

    A mandi often reports several varieties of the same crop on a day; the median of
    their modal prices is used as that mandi's price for the day.
    """
    if silver.empty:
        return pd.DataFrame(
            columns=["arrival_date", *SERIES_COLS, "modal_price", "min_price", "max_price",
                     "n_varieties", "source", "week_start", "month", "year", "modal_7d_avg"]
        )

    gold = silver.groupby(["arrival_date", *SERIES_COLS], as_index=False).agg(
        modal_price=("modal_price", "median"),
        min_price=("min_price", "min"),
        max_price=("max_price", "max"),
        n_varieties=("variety", "nunique"),
        source=("source", "first"),
    )
    gold["modal_price"] = gold["modal_price"].round(2)
    gold["week_start"] = gold["arrival_date"] - pd.to_timedelta(gold["arrival_date"].dt.weekday, unit="D")
    gold["month"] = gold["arrival_date"].dt.month
    gold["year"] = gold["arrival_date"].dt.year

    parts = []
    for _, grp in gold.groupby(SERIES_COLS, sort=False):
        grp = grp.sort_values("arrival_date").copy()
        # Calendar-day window: mandis don't report every day, so "7D" is not the same as 7 rows.
        grp["modal_7d_avg"] = grp.rolling("7D", on="arrival_date")["modal_price"].mean().round(2)
        parts.append(grp)

    gold = pd.concat(parts, ignore_index=True)
    gold["n_varieties"] = gold["n_varieties"].astype(np.int64)
    return gold.sort_values(["commodity", "state", "market", "arrival_date"]).reset_index(drop=True)
