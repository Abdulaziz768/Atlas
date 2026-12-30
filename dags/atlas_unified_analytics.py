
import json
from datetime import datetime, timedelta, timezone
from io import BytesIO

import boto3
import pandas as pd

from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator
from airflow.providers.databricks.hooks.databricks import DatabricksHook
from airflow.providers.databricks.operators.databricks import (
    DatabricksRunNowOperator,
)

from atlas.api.snowflake import get_connection


DATABRICKS_JOB_ID = 424110113482864
DATABRICKS_CONN_ID = "atlas_databricks"

S3_BUCKET = "atlas-raw-data-6304"
S3_PREFIX = "exports/unified_market_analytics"

SOURCE_TABLE = "atlas_catalog.atlas_v2.unified_market_analytics_v2"
OUTPUT_TABLE = "ATLAS_DB.CORE.UNIFIED_MARKET_ANALYTICS"

MAX_NOTEBOOK_OUTPUT_BYTES = 4 * 1024 * 1024

EXPECTED_COLUMNS = {
    "ticker",
    "date",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "streaming_window_count",
    "streaming_total_trades",
    "streaming_total_quantity",
    "average_stream_price",
    "first_window",
    "last_window",
    "has_streaming_data",
}

REQUIRED_COLUMNS = {
    "ticker",
    "date",
    "has_streaming_data",
}

OUTPUT_COLUMNS = [
    "ticker",
    "date",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "streaming_window_count",
    "streaming_total_trades",
    "streaming_total_quantity",
    "average_stream_price",
    "first_window",
    "last_window",
    "has_streaming_data",
]


def normalize_timestamp(value):
    """Convert an ISO timestamp into a timezone-naive UTC datetime."""
    if value is None:
        return None

    timestamp = pd.to_datetime(value, utc=True)

    return timestamp.to_pydatetime().replace(tzinfo=None)


def transfer_unified_analytics(**context):
    ti = context["ti"]

    # 1. Retrieve the Databricks run ID.
    run_id = ti.xcom_pull(
        task_ids="run_unified_analytics",
        key="run_id",
    )

    if not run_id:
        raise ValueError("Databricks run ID was not found in XCom.")

    # 2. Retrieve the notebook output.
    hook = DatabricksHook(databricks_conn_id=DATABRICKS_CONN_ID)

    # The XCom contains the parent job run ID.
    parent_run = hook.get_run(run_id)
    tasks = parent_run.get("tasks", [])

    # Retrieve the output from the individual notebook task.
    notebook_tasks = [
        task for task in tasks
        if task.get("notebook_task") is not None
    ]

    if len(notebook_tasks) != 1:
        raise ValueError(
            f"Expected exactly one notebook task, found {len(notebook_tasks)}. "
            f"Tasks: {tasks}"
        )

    task_run_id = notebook_tasks[0].get("run_id")

    if not task_run_id:
        raise ValueError(f"Notebook task has no run_id: {notebook_tasks[0]}")

    print(f"Parent Databricks run ID: {run_id}")
    print(f"Notebook task run ID: {task_run_id}")

    run_output = hook.get_run_output(task_run_id)
    notebook_output = run_output.get("notebook_output") or {}

    if notebook_output.get("truncated"):
        raise ValueError("Databricks notebook output was truncated.")

    result = notebook_output.get("result")

    if not result:
        raise ValueError("Databricks notebook returned no result.")

    if len(result.encode("utf-8")) > MAX_NOTEBOOK_OUTPUT_BYTES:
        raise ValueError("Databricks handoff exceeds the 4 MB limit.")

    payload = json.loads(result)

    if payload.get("status") != "success":
        raise ValueError("Databricks notebook did not report success.")

    if payload.get("table") != SOURCE_TABLE:
        raise ValueError(
            f"Unexpected source table: {payload.get('table')}"
        )

    records = payload.get("records", [])

    if not isinstance(records, list) or not records:
        raise ValueError("Databricks returned no unified records.")

    if payload.get("row_count") != len(records):
        raise ValueError(
            "Unified dataset row count validation failed."
        )

    # 3. Validate schema and normalize nullable fields.
    normalized_records = []

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(
                f"Invalid record at index {index}: expected an object."
            )

        unexpected = set(record.keys()) - EXPECTED_COLUMNS
        missing_required = REQUIRED_COLUMNS - set(record.keys())

        if unexpected:
            raise ValueError(
                f"Unexpected columns in record {index}: {unexpected}"
            )

        if missing_required:
            raise ValueError(
                f"Missing required columns in record {index}: "
                f"{missing_required}"
            )

        normalized_records.append({
            column: record.get(column)
            for column in OUTPUT_COLUMNS
        })

    records = normalized_records

    if any(
        not row["ticker"] or not row["date"]
        for row in records
    ):
        raise ValueError(
            "Null ticker or date found in unified dataset."
        )

    keys = [
        (row["ticker"], row["date"])
        for row in records
    ]

    if len(keys) != len(set(keys)):
        raise ValueError(
            "Duplicate ticker/date keys found."
        )

    expected_tickers = {row["ticker"] for row in records}

    # 4. Write the Parquet backup to S3.
    df = pd.DataFrame(records, columns=OUTPUT_COLUMNS)

    df["date"] = pd.to_datetime(df["date"]).dt.date

    for column in ["first_window", "last_window"]:
        df[column] = pd.to_datetime(
            df[column],
            utc=True,
        ).dt.tz_convert(None)

    parquet_buffer = BytesIO()

    df.to_parquet(
        parquet_buffer,
        engine="pyarrow",
        index=False,
    )

    parquet_buffer.seek(0)

    s3_key = (
        f"{S3_PREFIX}/run_id={run_id}/"
        "unified_market_analytics.parquet"
    )

    boto3.client("s3").put_object(
        Bucket=S3_BUCKET,
        Key=s3_key,
        Body=parquet_buffer.getvalue(),
        ContentType="application/octet-stream",
    )

    print(
        f"S3 backup written: "
        f"s3://{S3_BUCKET}/{s3_key}"
    )

    # 5. Load the same snapshot into Snowflake.
    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {OUTPUT_TABLE} (
                TICKER VARCHAR NOT NULL,
                DATE DATE NOT NULL,
                OPEN FLOAT,
                HIGH FLOAT,
                LOW FLOAT,
                CLOSE FLOAT,
                VOLUME NUMBER(38, 0),
                STREAMING_WINDOW_COUNT NUMBER(38, 0),
                STREAMING_TOTAL_TRADES NUMBER(38, 0),
                STREAMING_TOTAL_QUANTITY NUMBER(38, 0),
                AVERAGE_STREAM_PRICE FLOAT,
                FIRST_WINDOW TIMESTAMP_NTZ,
                LAST_WINDOW TIMESTAMP_NTZ,
                HAS_STREAMING_DATA BOOLEAN
            )
            """
        )

        insert_sql = f"""
            INSERT INTO {OUTPUT_TABLE} (
                TICKER,
                DATE,
                OPEN,
                HIGH,
                LOW,
                CLOSE,
                VOLUME,
                STREAMING_WINDOW_COUNT,
                STREAMING_TOTAL_TRADES,
                STREAMING_TOTAL_QUANTITY,
                AVERAGE_STREAM_PRICE,
                FIRST_WINDOW,
                LAST_WINDOW,
                HAS_STREAMING_DATA
            )
            VALUES (
                %s,
                TO_DATE(%s),
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s
            )
        """

        rows = []

        for record in records:
            rows.append((
                record["ticker"],
                record["date"],
                record["open"],
                record["high"],
                record["low"],
                record["close"],
                record["volume"],
                record["streaming_window_count"],
                record["streaming_total_trades"],
                record["streaming_total_quantity"],
                record["average_stream_price"],
                normalize_timestamp(record["first_window"]),
                normalize_timestamp(record["last_window"]),
                record["has_streaming_data"],
            ))

        # 6. Replace and validate the snapshot transactionally.
        connection.autocommit(False)

        try:
            cursor.execute(
                f"DELETE FROM {OUTPUT_TABLE}"
            )

            cursor.executemany(
                insert_sql,
                rows,
            )

            cursor.execute(
                f"""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT TICKER)
                FROM {OUTPUT_TABLE}
                """
            )

            snowflake_count, ticker_count = cursor.fetchone()

            if snowflake_count != len(records):
                raise ValueError(
                    f"Snowflake row count mismatch: "
                    f"expected {len(records)}, "
                    f"got {snowflake_count}."
                )

            if ticker_count != len(expected_tickers):
                raise ValueError(
                    f"Snowflake ticker count mismatch: "
                    f"expected {len(expected_tickers)}, "
                    f"got {ticker_count}."
                )

            connection.commit()

        except Exception:
            connection.rollback()
            raise

        print(f"Snowflake table: {OUTPUT_TABLE}")
        print(f"Validated rows: {snowflake_count}")
        print(f"Distinct tickers: {ticker_count}")

    finally:
        cursor.close()
        connection.close()

    print(
        "Unified analytics transfer completed successfully."
    )


with DAG(
    dag_id="atlas_unified_analytics",
    description=(
        "Build unified analytics in Databricks "
        "and deliver to S3 and Snowflake"
    ),
    start_date=datetime(2026, 12, 27),
    schedule=None,
    catchup=False,
    default_args={
        "owner": "atlas",
        "retries": 1,
        "retry_delay": timedelta(minutes=2),
    },
    tags=[
        "atlas",
        "databricks",
        "unified-analytics",
    ],
) as dag:

    run_unified_analytics = DatabricksRunNowOperator(
        task_id="run_unified_analytics",
        databricks_conn_id=DATABRICKS_CONN_ID,
        job_id=DATABRICKS_JOB_ID,
        wait_for_termination=True,
        polling_period_seconds=30,
    )

    transfer_unified_data = PythonOperator(
        task_id="transfer_unified_data",
        python_callable=transfer_unified_analytics,
    )

    run_unified_analytics >> transfer_unified_data
