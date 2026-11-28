"""How much more does a farmer earn by selling at a better mandi, after transport?

    python business_case/compute_uplift.py --crop Onion --state "Uttar Pradesh" --home Mathura

Reads gold_daily_prices from the warehouse and distances from mandi_distances.csv.
Net gain per quintal = (price at other mandi - price at home mandi)
                       - transport cost - extra market charges.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from mandipulse import warehouse
from mandipulse.config import WAREHOUSE_PATH, load_settings

HERE = Path(__file__).parent


def compute(
    gold: pd.DataFrame,
    distances: pd.DataFrame,
    crop: str,
    state: str,
    home: str,
    days: int,
    cost_per_km: float,
    charges_pct: float,
) -> pd.DataFrame:
    g = gold[(gold["commodity"].str.lower() == crop.lower()) & (gold["state"].str.lower() == state.lower())]
    if g.empty:
        raise SystemExit(f"No data for {crop} in {state}.")
    latest = g["arrival_date"].max()
    recent = g[g["arrival_date"] > latest - pd.Timedelta(days=days)]

    prices = recent.groupby("market")["modal_price"].agg(["mean", "count"]).rename(
        columns={"mean": "avg_price", "count": "days"}
    )
    prices.index = prices.index.str.lower()
    if home.lower() not in prices.index:
        raise SystemExit(f"Home mandi '{home}' has no prices in the last {days} days. Options: {list(prices.index)}")
    home_price = prices.loc[home.lower(), "avg_price"]

    d = distances[distances["home_market"].str.lower() == home.lower()].copy()
    d["key"] = d["market"].str.lower()
    d = d.merge(prices, left_on="key", right_index=True, how="inner")

    d["price_gap"] = d["avg_price"] - home_price
    d["transport_cost"] = d["distance_km"] * cost_per_km
    d["extra_charges"] = d["avg_price"] * charges_pct
    d["net_gain_per_qtl"] = d["price_gap"] - d["transport_cost"] - d["extra_charges"]
    d["home_price"] = home_price
    d["window_end"] = latest
    cols = ["market", "distance_km", "days", "home_price", "avg_price", "price_gap",
            "transport_cost", "net_gain_per_qtl", "window_end"]
    out = d[cols].sort_values("net_gain_per_qtl", ascending=False).reset_index(drop=True)
    numeric = out.select_dtypes("number").columns
    out[numeric] = out[numeric].round(0)
    return out


def main() -> None:
    settings = load_settings()
    biz = settings["business"]

    parser = argparse.ArgumentParser()
    parser.add_argument("--crop", required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--home", required=True, help="the mandi the farmer usually sells at")
    parser.add_argument("--days", type=int, default=28, help="average prices over this many days")
    parser.add_argument("--lot", type=float, default=biz["default_lot_quintals"], help="quintals per trip")
    parser.add_argument("--distances", default=HERE / "mandi_distances.csv")
    args = parser.parse_args()

    con = warehouse.connect(WAREHOUSE_PATH, read_only=True)
    gold = warehouse.query(con, "SELECT * FROM gold_daily_prices")
    con.close()
    gold["arrival_date"] = pd.to_datetime(gold["arrival_date"])

    if (gold["source"] == "sample").any():
        print("WARNING: warehouse contains SAMPLE (synthetic) data - do not use these numbers in your case.\n")

    table = compute(
        gold,
        pd.read_csv(args.distances),
        args.crop,
        args.state,
        args.home,
        args.days,
        biz["transport_cost_per_quintal_per_km"],
        biz["market_charges_pct"],
    )
    pd.set_option("display.width", 160)
    print(table.to_string(index=False))

    best = table.iloc[0] if len(table) else None
    print()
    if best is None or best["net_gain_per_qtl"] <= 0:
        print(f"Selling at {args.home} is the best option after transport costs.")
    else:
        per_trip = best["net_gain_per_qtl"] * args.lot
        print(
            f"A farmer near {args.home} earns about Rs {best['net_gain_per_qtl']:,.0f}/quintal more by selling "
            f"{args.crop.lower()} at {best['market']} ({best['distance_km']:.0f} km) instead - "
            f"roughly Rs {per_trip:,.0f} on a {args.lot:.0f}-quintal load "
            f"(prices averaged over the {args.days} days to {best['window_end']:%d %b %Y})."
        )
    print(f"Assumes transport at Rs {biz['transport_cost_per_quintal_per_km']}/quintal/km - see config/settings.yaml.")


if __name__ == "__main__":
    main()
