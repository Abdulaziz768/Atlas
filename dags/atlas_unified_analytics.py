from datetime import datetime, timedelta

from airflow import DAG
from airflow.providers.databricks.operators.databricks import (
    DatabricksRunNowOperator,
)

DATABRICKS_JOB_ID = 424110113482864

with DAG(
    dag_id="atlas_unified_analytics",
    description="Run Atlas unified batch and streaming analytics in Databricks",
    start_date=datetime(2026, 12, 27),
    schedule=None,
    catchup=False,
    default_args={
        "owner": "atlas",
        "retries": 1,
        "retry_delay": timedelta(minutes=2),
    },
    tags=["atlas", "databricks", "unified-analytics"],
) as dag:

    run_unified_analytics = DatabricksRunNowOperator(
        task_id="run_unified_analytics",
        databricks_conn_id="atlas_databricks",
        job_id=DATABRICKS_JOB_ID,
        wait_for_termination=True,
        polling_period_seconds=30,
    )
