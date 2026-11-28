# Databricks notebook source
# MAGIC %md
# MAGIC # 03 · Gold — price per crop × mandi × day
# MAGIC
# MAGIC A mandi often reports several varieties of a crop on the same day. Gold keeps one row
# MAGIC per crop × mandi × day using the **median** modal price across varieties, plus a
# MAGIC 7-calendar-day rolling average (mandis skip days, so 7 rows ≠ 7 days).

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "mandipulse")
FQ = f"{dbutils.widgets.get('catalog')}.{dbutils.widgets.get('schema')}"

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE TABLE {FQ}.gold_daily_prices AS
WITH daily AS (
    SELECT
        arrival_date,
        commodity,
        state,
        district,
        market,
        round(median(modal_price), 2)  AS modal_price,
        min(min_price)                 AS min_price,
        max(max_price)                 AS max_price,
        count(DISTINCT variety)        AS n_varieties,
        max(source)                    AS source
    FROM {FQ}.silver_mandi_prices
    GROUP BY arrival_date, commodity, state, district, market
)
SELECT
    *,
    CAST(date_trunc('WEEK', arrival_date) AS DATE) AS week_start,
    month(arrival_date)                            AS month,
    year(arrival_date)                             AS year,
    round(avg(modal_price) OVER (
        PARTITION BY commodity, state, district, market
        ORDER BY unix_date(arrival_date)
        RANGE BETWEEN 6 PRECEDING AND CURRENT ROW
    ), 2) AS modal_7d_avg
FROM daily
""")

# COMMAND ----------

display(spark.sql(f"""
    SELECT commodity, state, count(DISTINCT market) AS mandis, min(arrival_date) AS first_day,
           max(arrival_date) AS last_day, count(*) AS rows
    FROM {FQ}.gold_daily_prices
    GROUP BY commodity, state
    ORDER BY commodity, state
"""))
