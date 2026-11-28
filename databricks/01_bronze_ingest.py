# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Bronze — ingest raw mandi prices
# MAGIC
# MAGIC Pulls today's prices from the data.gov.in Agmarknet API and appends them, untouched,
# MAGIC to `bronze_mandi_prices`. Each record is kept as a raw JSON string so a change in the
# MAGIC API's columns never breaks ingestion — parsing happens in silver.
# MAGIC
# MAGIC **One-time setup:** store the API key as a secret (run on your laptop):
# MAGIC ```
# MAGIC databricks secrets create-scope mandipulse
# MAGIC databricks secrets put-secret mandipulse data_gov_api_key
# MAGIC ```

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "mandipulse")
dbutils.widgets.text("crops", "Onion,Tomato,Potato")
dbutils.widgets.text("states", "Maharashtra,Uttar Pradesh,Karnataka,Madhya Pradesh")
dbutils.widgets.text("resource_id", "9ef84268-d588-465a-a308-a864a43d0070")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
CROPS = [c.strip() for c in dbutils.widgets.get("crops").split(",") if c.strip()]
STATES = [s.strip() for s in dbutils.widgets.get("states").split(",") if s.strip()]
RESOURCE_ID = dbutils.widgets.get("resource_id")
BRONZE = f"{CATALOG}.{SCHEMA}.bronze_mandi_prices"

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {BRONZE} (
        raw_json STRING,
        request_commodity STRING,
        request_state STRING,
        source STRING,
        ingested_at TIMESTAMP,
        ingest_date DATE
    )
""")

# COMMAND ----------

# Reuse the same API client as the local pipeline (repo cloned as a Databricks Git folder).
import os
import sys

sys.path.append(os.path.abspath("../src"))
from mandipulse.extract import DataGovClient

api_key = dbutils.secrets.get(scope="mandipulse", key="data_gov_api_key")
client = DataGovClient(api_key=api_key, base_url="https://api.data.gov.in/resource", resource_id=RESOURCE_ID)

# COMMAND ----------

import json
import time
from datetime import datetime, timezone

now = datetime.now(timezone.utc)
rows = []
for crop in CROPS:
    for state in STATES:
        records = client.fetch({"commodity": crop, "state": state})
        print(f"{crop:<8} {state:<16} {len(records):>5} records")
        for rec in records:
            rows.append((json.dumps(rec, ensure_ascii=False), crop, state, "api", now, now.date()))
        time.sleep(0.5)

print(f"Total: {len(rows)} records")

# COMMAND ----------

# Idempotent: re-running today replaces today's API rows instead of duplicating them.
if rows:
    schema = "raw_json STRING, request_commodity STRING, request_state STRING, source STRING, ingested_at TIMESTAMP, ingest_date DATE"
    df = spark.createDataFrame(rows, schema)
    spark.sql(f"DELETE FROM {BRONZE} WHERE ingest_date = DATE'{now.date()}' AND source = 'api'")
    df.write.mode("append").saveAsTable(BRONZE)
else:
    print("No records returned - prices may not be published yet today.")

display(spark.sql(f"SELECT ingest_date, source, count(*) AS rows FROM {BRONZE} GROUP BY 1, 2 ORDER BY 1 DESC LIMIT 10"))
