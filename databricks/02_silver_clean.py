# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Silver — parse, validate, deduplicate
# MAGIC
# MAGIC Same rules as `src/mandipulse/transform.py`:
# MAGIC * column names lower-cased (resources disagree on `arrival_date` vs `Arrival_Date`)
# MAGIC * dates parsed from `dd/MM/yyyy`, prices cast to numbers
# MAGIC * rows rejected if prices are missing, non-positive, or modal is outside min–max
# MAGIC * duplicates (same mandi, crop, variety, grade, day) keep the latest ingest

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "mandipulse")
FQ = f"{dbutils.widgets.get('catalog')}.{dbutils.widgets.get('schema')}"
MAX_INVALID_SHARE = 0.10

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE TEMP VIEW typed_prices AS
WITH parsed AS (
    SELECT
        transform_keys(from_json(raw_json, 'map<string,string>'), (k, v) -> lower(k)) AS r,
        request_state,
        source,
        ingested_at
    FROM {FQ}.bronze_mandi_prices
)
SELECT
    initcap(trim(coalesce(try_element_at(r, 'state'), request_state)))  AS state,
    initcap(trim(coalesce(try_element_at(r, 'district'), 'NA')))         AS district,
    initcap(trim(try_element_at(r, 'market')))                           AS market,
    initcap(trim(try_element_at(r, 'commodity')))                        AS commodity,
    coalesce(nullif(trim(try_element_at(r, 'variety')), ''), 'NA')       AS variety,
    coalesce(nullif(trim(try_element_at(r, 'grade')), ''), 'NA')         AS grade,
    coalesce(
        to_date(try_to_timestamp(try_element_at(r, 'arrival_date'), 'dd/MM/yyyy')),
        to_date(try_to_timestamp(try_element_at(r, 'arrival_date'), 'yyyy-MM-dd'))
    )                                                                    AS arrival_date,
    try_cast(replace(try_element_at(r, 'min_price'), ',', '') AS DOUBLE)   AS min_price,
    try_cast(replace(try_element_at(r, 'max_price'), ',', '') AS DOUBLE)   AS max_price,
    try_cast(replace(try_element_at(r, 'modal_price'), ',', '') AS DOUBLE) AS modal_price,
    source,
    ingested_at
FROM parsed
""")

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE TEMP VIEW valid_prices AS
SELECT *
FROM typed_prices
WHERE state IS NOT NULL
  AND market IS NOT NULL
  AND commodity IS NOT NULL
  AND arrival_date IS NOT NULL
  AND arrival_date <= date_add(current_date(), 1)
  AND min_price > 0 AND max_price > 0 AND modal_price > 0
  AND min_price <= max_price
  AND modal_price BETWEEN min_price AND max_price
  AND modal_price <= 100000
""")

spark.sql(f"""
CREATE OR REPLACE TABLE {FQ}.silver_mandi_prices AS
WITH ranked AS (
    SELECT
        *,
        row_number() OVER (
            PARTITION BY arrival_date, state, district, market, commodity, variety, grade
            ORDER BY ingested_at DESC
        ) AS rn
    FROM valid_prices
)
SELECT * EXCEPT (rn) FROM ranked WHERE rn = 1
""")

# COMMAND ----------

# Quality gate: stop the job if too many raw rows were rejected.
raw_count = spark.table("typed_prices").count()
valid_count = spark.table("valid_prices").count()
silver_count = spark.table(f"{FQ}.silver_mandi_prices").count()
dupes = spark.sql(f"""
    SELECT count(*) AS n FROM (
        SELECT 1 FROM {FQ}.silver_mandi_prices
        GROUP BY arrival_date, state, district, market, commodity, variety, grade
        HAVING count(*) > 1
    )
""").first()["n"]

invalid = raw_count - valid_count
share = invalid / raw_count if raw_count else 0
print(f"raw={raw_count}  valid={valid_count}  silver={silver_count}  invalid={invalid} ({share:.1%})  duplicate_keys={dupes}")
assert raw_count > 0, "Bronze is empty"
assert dupes == 0, "Duplicate keys in silver"
assert share <= MAX_INVALID_SHARE, f"{share:.1%} of rows invalid (limit {MAX_INVALID_SHARE:.0%})"
