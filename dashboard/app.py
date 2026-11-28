"""MandiPulse dashboard - "Where should I sell this week?"

    streamlit run dashboard/app.py
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from mandipulse import warehouse
from mandipulse.config import WAREHOUSE_PATH

st.set_page_config(page_title="MandiPulse", page_icon="🧅", layout="wide")


@st.cache_data(ttl=600)
def load_table(name: str) -> pd.DataFrame:
    con = warehouse.connect(WAREHOUSE_PATH, read_only=True)
    try:
        return warehouse.query(con, f"SELECT * FROM {name}")
    finally:
        con.close()


if not WAREHOUSE_PATH.exists():
    st.error("No warehouse found. Run `python -m mandipulse.pipeline build` first.")
    st.stop()

gold = load_table("gold_daily_prices")
alerts = load_table("price_alerts")
gold["arrival_date"] = pd.to_datetime(gold["arrival_date"])
if not alerts.empty:
    alerts["arrival_date"] = pd.to_datetime(alerts["arrival_date"])

# ---------------------------------------------------------------- sidebar
st.sidebar.title("MandiPulse")
crop = st.sidebar.selectbox("Crop", sorted(gold["commodity"].unique()))
states = sorted(gold.loc[gold["commodity"] == crop, "state"].unique())
state = st.sidebar.selectbox("State", states)
lookback = st.sidebar.select_slider("Trend window (days)", options=[30, 60, 90, 180], value=90)

view = gold[(gold["commodity"] == crop) & (gold["state"] == state)]
latest = view["arrival_date"].max()
week = view[view["arrival_date"] > latest - pd.Timedelta(days=7)]

st.sidebar.caption(f"Latest price in data: {latest:%d %b %Y}")
if (gold["source"] == "sample").any():
    st.sidebar.warning("Showing SAMPLE (synthetic) data. Do not quote these numbers.")

# ---------------------------------------------------------------- header + KPIs
st.title(f"Where should I sell {crop.lower()} this week?")
st.caption(f"{state} · modal prices in ₹ per quintal · 7 days to {latest:%d %b %Y}")

if week.empty:
    st.warning("No prices for this crop and state in the last 7 days of data.")
    st.stop()

ranking = (
    week.groupby(["market", "district"], as_index=False)
    .agg(avg_price=("modal_price", "mean"), days=("modal_price", "size"))
    .sort_values("avg_price", ascending=False)
)
state_median = ranking["avg_price"].median()
best = ranking.iloc[0]
if alerts.empty:
    recent_alerts = alerts
else:
    recent_alerts = alerts[
        (alerts["commodity"] == crop)
        & (alerts["state"] == state)
        & (alerts["arrival_date"] > latest - pd.Timedelta(days=7))
    ]

c1, c2, c3 = st.columns(3)
c1.metric("Best mandi this week", best["market"], f"₹{best['avg_price']:,.0f}/qtl")
c2.metric(
    "Premium vs typical mandi",
    f"₹{best['avg_price'] - state_median:,.0f}/qtl",
    f"{(best['avg_price'] / state_median - 1):+.1%}",
)
c3.metric("Price alerts (last 7 days)", len(recent_alerts))

# ---------------------------------------------------------------- ranking chart
left, right = st.columns([1, 1])
with left:
    st.subheader("Mandis ranked by average price")
    fig = px.bar(
        ranking.sort_values("avg_price"),
        x="avg_price",
        y="market",
        orientation="h",
        labels={"avg_price": "₹ per quintal", "market": ""},
        hover_data={"days": True, "district": True},
    )
    fig.add_vline(x=state_median, line_dash="dash", annotation_text="median")
    fig.update_layout(height=420, margin=dict(l=0, r=10, t=10, b=0))
    st.plotly_chart(fig)

with right:
    st.subheader("Price trend (7-day average)")
    default = ranking["market"].head(3).tolist()
    picked = st.multiselect("Mandis", ranking["market"].tolist(), default=default)
    trend = view[
        view["market"].isin(picked) & (view["arrival_date"] > latest - pd.Timedelta(days=lookback))
    ]
    fig = px.line(
        trend,
        x="arrival_date",
        y="modal_7d_avg",
        color="market",
        labels={"arrival_date": "", "modal_7d_avg": "₹ per quintal", "market": "Mandi"},
    )
    fig.update_layout(height=420, margin=dict(l=0, r=10, t=10, b=0))
    st.plotly_chart(fig)

# ---------------------------------------------------------------- alerts
st.subheader("Recent price alerts")
if recent_alerts.empty:
    st.info("No unusual price moves in the last 7 days.")
else:
    show = recent_alerts.assign(
        date=recent_alerts["arrival_date"].dt.strftime("%d %b"),
        move=(recent_alerts["pct_vs_baseline"] * 100).round(0).astype(int).astype(str) + "%",
    )[["date", "market", "direction", "modal_price", "baseline_median", "move"]]
    st.dataframe(
        show.rename(columns={"modal_price": "price", "baseline_median": "usual price (28-day median)"}),
        hide_index=True,
    )

st.caption(
    "Source: Agmarknet via data.gov.in. Prices are wholesale modal prices reported by mandis, "
    "not farm-gate prices - transport and mandi charges are not deducted."
)
