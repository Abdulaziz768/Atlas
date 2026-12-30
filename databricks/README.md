# Atlas — Databricks Unified Analytics

## Overview

Pipeline 3 combines historical batch stock data from Atlas Pipeline 1 with aggregated streaming market data from Pipeline 2.

Databricks performs the unified transformation and writes the result to a Delta table. Apache Airflow orchestrates the Databricks job and transfers the resulting dataset to Amazon S3 and Snowflake.

## Architecture

1. **Batch source:** Historical OHLCV stock data.
2. **Streaming source:** Kafka-based market trade aggregates.
3. **Processing:** Databricks Spark transformations.
4. **Unified output:** `atlas_catalog.atlas_v2.unified_market_analytics_v2`
5. **Orchestration:** Airflow DAG `atlas_unified_analytics`.
6. **Data export:** Databricks notebook output retrieved by Airflow.
7. **Backup:** Amazon S3 Parquet export.
8. **Analytics destination:** Snowflake `ATLAS_DB.CORE.UNIFIED_MARKET_ANALYTICS`.

## Databricks Job

| Property | Value |
|---|---|
| Job name | `atlas_unified_analytics` |
| Job ID | `424110113482864` |
| Task key | `unified_analytics` |
| Notebook | `atlas_unified_analytics_clean` |
| Schedule | None |
| Trigger | Manual Airflow DAG trigger |

The job currently contains one notebook task and has no task parameters.

## Repository Structure

```text
databricks/
├── notebooks/
│   └── atlas_unified_analytics.py
├── jobs/
│   └── atlas_unified_analytics.json
└── README.md
```

## Airflow Execution

The Airflow DAG executes two tasks:

1. `run_unified_analytics`: Launches the Databricks job and waits for completion.
2. `transfer_unified_data`: Retrieves the individual notebook task output, validates the JSON payload, writes a Parquet backup to S3, and replaces the Snowflake destination data transactionally.

The notebook returns its output using `dbutils.notebook.exit()`.

## Validation Results

Last successful end-to-end execution: December 29, 2026.

| Metric | Result |
|---|---:|
| Unified records | 534 |
| Distinct tickers | 3 |
| Earliest date | 2026-04-15 |
| Latest date | 2026-12-25 |
| Rows with streaming data | 5 |
| Total streaming trades | 63 |

### Streaming metrics by ticker

| Ticker | Rows | Streaming rows | Trades |
|---|---:|---:|---:|
| AAPL | 180 | 3 | 31 |
| MSFT | 177 | 1 | 17 |
| NVDA | 177 | 1 | 15 |

## Important Notes

- The Databricks notebook source is version-controlled in this repository.
- The JSON job file documents the current workspace job; it is not a directly deployable Jobs API definition.
- Databricks credentials, AWS credentials, and Snowflake secrets must be configured separately.
- The current Databricks job has no schedule. Airflow controls its execution.
- Snowflake is the analytics serving destination, while S3 retains the Parquet export.
