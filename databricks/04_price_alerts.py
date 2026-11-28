# Databricks notebook source
# MAGIC %md
# MAGIC # 04 · Price-spike and crash alerts
# MAGIC
# MAGIC Reuses `mandipulse.anomaly` (robust z-score on a 28-day baseline) so local and
# MAGIC Databricks alerts are identical. Gold is small — a few crops × a few hundred mandis —
# MAGIC so the scoring runs in pandas on the driver. At national scale this would move to
# MAGIC `groupBy(...).applyInPandas(...)`.

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "mandipulse")
FQ = f"{dbutils.widgets.get('catalog')}.{dbutils.widgets.get('schema')}"

ALERT_PARAMS = {"window_days": 28, "min_history": 10, "z_threshold": 3.5, "min_pct_move": 0.20}

# COMMAND ----------

import os
import sys

import pandas as pd

sys.path.append(os.path.abspath("../src"))
from mandipulse.anomaly import find_alerts

gold = spark.table(f"{FQ}.gold_daily_prices").select(
    "commodity", "state", "district", "market", "arrival_date", "modal_price"
).toPandas()
gold["arrival_date"] = pd.to_datetime(gold["arrival_date"])

alerts = find_alerts(gold, **ALERT_PARAMS)
alerts["arrival_date"] = alerts["arrival_date"].dt.date
print(f"{len(alerts)} alerts")

# COMMAND ----------

schema = """
    commodity STRING, state STRING, district STRING, market STRING, arrival_date DATE,
    modal_price DOUBLE, baseline_median DOUBLE, robust_z DOUBLE, pct_vs_baseline DOUBLE, direction STRING
"""
alerts_sdf = spark.createDataFrame(alerts.astype(object).where(alerts.notna(), None), schema)
alerts_sdf.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{FQ}.price_alerts")

display(spark.sql(f"SELECT * FROM {FQ}.price_alerts ORDER BY arrival_date DESC LIMIT 50"))
