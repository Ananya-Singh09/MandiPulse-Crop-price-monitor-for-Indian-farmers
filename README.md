# MandiPulse — crop price monitor for Indian farmers

Onion, tomato and potato prices swing sharply between mandis and from week to week. Farmers
and FPOs often sell at the wrong time or in the wrong market because they can't see prices
elsewhere. The government publishes daily prices from thousands of mandis (Agmarknet, via
data.gov.in), but almost nobody turns that data into a decision.

**Live demo:** https://mandipulse-g9q1.onrender.com
(free hosting: the first load after a quiet period takes ~30-60 seconds. The demo runs on
clearly-labelled sample data until a data.gov.in API key is added.)

MandiPulse pulls those prices every day, cleans them, flags sudden spikes and crashes, and
answers one question: **"Where should I sell this week, and is it worth the trip?"**

## Architecture

```
data.gov.in API ──► bronze (raw JSON) ──► silver (clean, typed, deduped) ──► gold (crop × mandi × day)
  + CSV backfill          │                     │ quality checks                 │
                          │                     └─ rejected rows + reasons       ├─► price_alerts (robust z-score)
                          │                                                      ├─► SQL analysis (sql/)
                          │                                                      ├─► Streamlit dashboard
                          └──────── same layers on Databricks (databricks/) ─────└─► business case (₹/quintal)
```

| Part | Where | What it shows |
|---|---|---|
| Daily pipeline + quality checks | `src/mandipulse/` | Data engineering |
| Lakehouse (bronze → silver → gold) | `databricks/` | Data engineering |
| Price-spike alerts | `src/mandipulse/anomaly.py` | Data / ML |
| SQL analysis | `sql/` | Data analysis |
| Dashboard | `dashboard/app.py` | Data analysis |
| Business case | `business_case/` | Business analysis |

## Quick start

```bash
git clone https://github.com/<you>/mandipulse.git
cd mandipulse
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .

cp .env.example .env               # Windows: copy .env.example .env
# put your data.gov.in API key in .env

pytest -q                          # all tests should pass
```

### Try it with sample data (no API key needed)

```bash
python -m mandipulse.pipeline sample
python -m mandipulse.pipeline build
streamlit run dashboard/app.py
```

Sample rows are tagged `source = sample` and the dashboard shows a warning while they are present.
Delete `data/` before loading real data.

### Real data

```bash
python -m mandipulse.pipeline run                        # fetch today's prices + rebuild
python -m mandipulse.pipeline import-csv onion_up.csv --state "Uttar Pradesh"   # backfill history
python -m mandipulse.pipeline build
python scripts/run_analysis.py                           # runs sql/*.sql, saves reports/*.csv
python business_case/compute_uplift.py --crop Onion --state "Uttar Pradesh" --home Mathura
```

The API only returns the **current day's** prices, so history builds up as the daily job runs.
For backfill, download historical CSVs from data.gov.in or agmarknet.gov.in and load them with
`import-csv`.

## Data

- **Source:** Agmarknet, published on [data.gov.in](https://data.gov.in) under the Open Government Data Licence – India
- **Grain:** one row per mandi × commodity × variety × grade × day
- **Prices:** ₹ per quintal — minimum, maximum and modal (most common) wholesale price

## Design decisions

- **Bronze keeps raw records untouched.** data.gov.in resources disagree on column names
  (`arrival_date` vs `Arrival_Date`); parsing happens in silver so a schema change never loses data.
- **Full refresh of silver and gold.** The data is small, so rebuilding from bronze each run is
  simpler and idempotent — re-running a day never creates duplicates.
- **Median across varieties for the gold price.** A mandi often reports several varieties a day;
  the median isn't pulled around by one premium variety.
- **Calendar-day rolling windows.** Mandis skip days, so a 7-row window isn't 7 days.
- **Robust z-score (median + MAD) for alerts.** One earlier spike would inflate a standard
  deviation and hide the next one. An alert also needs a ≥20% move so it matters to a farmer.
- **Quality gate.** The build stops if more than 10% of rows are invalid, keys are duplicated,
  or there is no data — the dashboard never shows half-broken numbers.

## Deploy (Docker / Render)

```bash
docker build -t mandipulse . && docker run -p 8501:10000 mandipulse     # http://localhost:8501
```
On start the container builds the warehouse and serves the dashboard (`scripts/start.sh`):
with `DATA_GOV_API_KEY` set it pulls today's real prices; without it, it generates sample
data and the dashboard says so. On Render: New → Web Service → this repo → Docker, and add
`DATA_GOV_API_KEY` under Environment.

## Databricks

1. In Databricks (Free Edition works): **Workspace → Create → Git folder**, paste this repo's URL.
2. Store the API key as a secret from your laptop:
   ```bash
   databricks secrets create-scope mandipulse
   databricks secrets put-secret mandipulse data_gov_api_key
   ```
3. Run `databricks/01_bronze_ingest` → `02_silver_clean` → `03_gold_prices` → `04_price_alerts`.
4. **Jobs & Pipelines → Create job** with the four notebooks as tasks in that order, scheduled
   daily at 20:00 IST (prices for the day are mostly published by evening).

## Limitations

- Modal prices are wholesale mandi prices, not what the farmer receives after fees.
- No arrival volumes — a mandi with a high price may not absorb a large extra load.
- Transport cost per quintal-km in `config/settings.yaml` is an assumption to verify locally.
- Not every mandi reports every day.
