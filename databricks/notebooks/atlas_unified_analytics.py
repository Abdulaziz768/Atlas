# Databricks notebook source
# COMMAND ----------
# MAGIC %md
# MAGIC # Atlas — Unified Market Analytics
# MAGIC 
# MAGIC **Purpose:** Combine historical batch OHLCV data with daily aggregated streaming market metrics.
# MAGIC 
# MAGIC **Sources**
# MAGIC - Batch: `atlas_catalog.atlas_v2.v1_batch_stock_prices`
# MAGIC - Streaming: `atlas_catalog.atlas_v2.v2_gold_market_metrics`
# MAGIC 
# MAGIC **Canonical output**
# MAGIC - `atlas_catalog.atlas_v2.unified_market_analytics_v2`
# MAGIC 
# MAGIC The pipeline uses a full outer join so batch-only and streaming-only ticker/date records are retained. The output is maintained with a Delta Lake `MERGE` keyed by `(ticker, date)`.
# COMMAND ----------
from pyspark.sql import functions as F
from delta.tables import DeltaTable

BATCH_TABLE = "atlas_catalog.atlas_v2.v1_batch_stock_prices"
STREAMING_TABLE = "atlas_catalog.atlas_v2.v2_gold_market_metrics"
OUTPUT_TABLE = "atlas_catalog.atlas_v2.unified_market_analytics_v2"

print(f"Batch source:     {BATCH_TABLE}")
print(f"Streaming source: {STREAMING_TABLE}")
print(f"Output table:     {OUTPUT_TABLE}")
# COMMAND ----------
# MAGIC %md
# MAGIC ## 1. Load and validate source data
# MAGIC 
# MAGIC Check that the source tables exist and that their merge keys are unique. A Delta `MERGE` must not receive multiple source rows for the same `(ticker, date)` key.
# COMMAND ----------
for table_name in (BATCH_TABLE, STREAMING_TABLE):
    if not spark.catalog.tableExists(table_name):
        raise ValueError(f"Required source table does not exist: {table_name}")

batch_df = spark.table(BATCH_TABLE)
streaming_df = spark.table(STREAMING_TABLE)

required_batch_columns = {"ticker", "date", "open", "high", "low", "close", "volume"}
required_streaming_columns = {
    "symbol", "window_start", "window_end",
    "average_price", "total_quantity", "total_trades"
}

missing_batch = required_batch_columns - set(batch_df.columns)
missing_streaming = required_streaming_columns - set(streaming_df.columns)

if missing_batch:
    raise ValueError(f"Missing batch columns: {sorted(missing_batch)}")
if missing_streaming:
    raise ValueError(f"Missing streaming columns: {sorted(missing_streaming)}")

batch_duplicates = (
    batch_df.groupBy("ticker", "date")
    .count()
    .filter(F.col("count") > 1)
    .limit(1)
    .count()
)
if batch_duplicates:
    raise ValueError("Batch source contains duplicate (ticker, date) keys.")

print(f"Batch rows: {batch_df.count():,}")
print(f"Streaming rows: {streaming_df.count():,}")
print("Source schema and batch merge-key checks passed.")
# COMMAND ----------
# MAGIC %md
# MAGIC ## 2. Aggregate streaming metrics by ticker and date
# MAGIC 
# MAGIC The average streaming price is quantity-weighted across the streaming windows for each ticker/date. A zero total quantity produces a null average rather than a divide-by-zero result.
# COMMAND ----------
streaming_daily = (
    streaming_df
    .withColumn("trading_date", F.to_date("window_start"))
    .groupBy("symbol", "trading_date")
    .agg(
        F.count("*").alias("streaming_window_count"),
        F.sum("total_trades").alias("streaming_total_trades"),
        F.sum("total_quantity").alias("streaming_total_quantity"),
        F.when(
            F.sum("total_quantity") != 0,
            F.sum(
                F.col("average_price") * F.col("total_quantity")
            ) / F.sum("total_quantity")
        ).alias("average_stream_price"),
        F.min("window_start").alias("first_window"),
        F.max("window_end").alias("last_window")
    )
)

streaming_duplicates = (
    streaming_daily.groupBy("symbol", "trading_date")
    .count()
    .filter(F.col("count") > 1)
    .limit(1)
    .count()
)
if streaming_duplicates:
    raise ValueError("Aggregated streaming data contains duplicate ticker/date keys.")

print(f"Aggregated streaming rows: {streaming_daily.count():,}")
# COMMAND ----------
# MAGIC %md
# MAGIC ## 3. Build the unified dataset
# MAGIC 
# MAGIC A **full outer join** preserves:
# MAGIC - Batch-only dates (OHLCV present, streaming metrics default to zero).
# MAGIC - Streaming-only dates (streaming metrics present, OHLCV remains null).
# MAGIC - Dates present in both sources.
# COMMAND ----------
unified_df = (
    batch_df.alias("b")
    .join(
        streaming_daily.alias("s"),
        (F.col("b.ticker") == F.col("s.symbol")) &
        (F.col("b.date") == F.col("s.trading_date")),
        "full_outer"
    )
    .select(
        F.coalesce(F.col("b.ticker"), F.col("s.symbol")).alias("ticker"),
        F.coalesce(F.col("b.date"), F.col("s.trading_date")).alias("date"),
        F.col("b.open").alias("open"),
        F.col("b.high").alias("high"),
        F.col("b.low").alias("low"),
        F.col("b.close").alias("close"),
        F.col("b.volume").alias("volume"),
        F.coalesce(F.col("s.streaming_window_count"), F.lit(0))
            .cast("long").alias("streaming_window_count"),
        F.coalesce(F.col("s.streaming_total_trades"), F.lit(0))
            .cast("long").alias("streaming_total_trades"),
        F.coalesce(F.col("s.streaming_total_quantity"), F.lit(0))
            .cast("long").alias("streaming_total_quantity"),
        F.col("s.average_stream_price").alias("average_stream_price"),
        F.col("s.first_window").alias("first_window"),
        F.col("s.last_window").alias("last_window"),
        F.col("s.symbol").isNotNull().alias("has_streaming_data")
    )
)

unified_duplicates = (
    unified_df.groupBy("ticker", "date")
    .count()
    .filter(F.col("count") > 1)
    .limit(1)
    .count()
)
if unified_duplicates:
    raise ValueError("Unified dataset contains duplicate (ticker, date) keys.")

print(f"Unified rows prepared: {unified_df.count():,}")
print(f"Tickers: {unified_df.select('ticker').distinct().count()}")
print(
    "Streaming-only rows:",
    unified_df.filter(
        F.col("open").isNull() & F.col("has_streaming_data")
    ).count()
)
print(
    "Batch-only rows:",
    unified_df.filter(
        F.col("open").isNotNull() & ~F.col("has_streaming_data")
    ).count()
)
# COMMAND ----------
# MAGIC %md
# MAGIC ## 4. Upsert into the canonical Delta table
# MAGIC 
# MAGIC The merge key is `(ticker, date)`. Matching records are updated; new ticker/date records are inserted. This makes repeated runs safe without creating duplicate keys.
# COMMAND ----------
# Validate primary keys before writing
if unified_df.filter(
    F.col("ticker").isNull() | F.col("date").isNull()
).limit(1).count():
    raise ValueError("Unified dataset contains null ticker/date keys.")

# Create or merge the Delta table
if not spark.catalog.tableExists(OUTPUT_TABLE):
    (
        unified_df.write
        .format("delta")
        .mode("errorifexists")
        .saveAsTable(OUTPUT_TABLE)
    )
    print(f"Created Delta table: {OUTPUT_TABLE}")
else:
    target = DeltaTable.forName(spark, OUTPUT_TABLE)

    (
        target.alias("t")
        .merge(
            unified_df.alias("s"),
            "t.ticker = s.ticker AND t.date = s.date"
        )
        .whenMatchedUpdateAll()
        .whenNotMatchedInsertAll()
        .execute()
    )
    print(f"Delta MERGE completed: {OUTPUT_TABLE}")
# COMMAND ----------
# MAGIC %md
# MAGIC ## 5. Validate the persisted output
# MAGIC 
# MAGIC Confirm row counts, ticker coverage, date range, streaming coverage, streaming-only records, and uniqueness of the merge key.
# COMMAND ----------
final_df = spark.table(OUTPUT_TABLE)

duplicate_key_count = (
    final_df.groupBy("ticker", "date")
    .count()
    .filter(F.col("count") > 1)
    .count()
)
if duplicate_key_count:
    raise ValueError(
        f"Output validation failed: {duplicate_key_count} duplicate ticker/date keys."
    )

summary = final_df.agg(
    F.count("*").alias("total_rows"),
    F.countDistinct("ticker").alias("distinct_tickers"),
    F.min("date").alias("earliest_date"),
    F.max("date").alias("latest_date"),
    F.sum(F.col("has_streaming_data").cast("int")).alias("rows_with_streaming"),
    F.sum(
        (F.col("open").isNull() & F.col("has_streaming_data")).cast("int")
    ).alias("streaming_only_rows")
)

summary.show(truncate=False)
print(f"Duplicate ticker/date keys: {duplicate_key_count}")
print(f"Validated output table: {OUTPUT_TABLE}")

display(final_df.orderBy("date", "ticker"))
# COMMAND ----------
import json

# Convert Spark Rows directly into Python dictionaries.
records = [
    row.asDict(recursive=True)
    for row in final_df.orderBy("date", "ticker").collect()
]

payload = {
    "status": "success",
    "table": OUTPUT_TABLE,
    "row_count": len(records),
    "records": records,
}

# Convert dates and timestamps into JSON-compatible strings.
payload_json = json.dumps(payload, default=str)

# Enforce the notebook handoff size limit.
if len(payload_json.encode("utf-8")) > 4 * 1024 * 1024:
    raise ValueError(
        "Unified dataset exceeds the 4 MB notebook handoff limit."
    )

print(f"Exported rows: {len(records)}")
print(f"Payload size: {len(payload_json.encode('utf-8'))} bytes")

dbutils.notebook.exit(payload_json)
