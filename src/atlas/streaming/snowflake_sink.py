import logging
import os

import snowflake.connector


logger = logging.getLogger(__name__)

DATABASE = os.getenv("SNOWFLAKE_DATABASE", "ATLAS_DB")
SCHEMA = os.getenv("SNOWFLAKE_SCHEMA", "CORE")
WAREHOUSE = os.getenv("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH")
ROLE = os.getenv("SNOWFLAKE_ROLE", "ACCOUNTADMIN")

TARGET_TABLE = f"{DATABASE}.{SCHEMA}.STREAMING_MARKET_METRICS"
STAGE_TABLE = "ATLAS_STREAMING_METRICS_STAGE"

BATCH_SIZE = 1000


def get_snowflake_connection():
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        password=os.environ["SNOWFLAKE_PASSWORD"],
        warehouse=WAREHOUSE,
        database=DATABASE,
        schema=SCHEMA,
        role=ROLE,
        autocommit=False,
    )


def write_gold_batch(batch_df, batch_id):
    """
    Deliver one Gold micro-batch to Snowflake.

    Uses a temporary staging table and MERGE so that
    retries do not create duplicate window/symbol records.
    """

    flattened_df = batch_df.selectExpr(
        "window.start AS window_start",
        "window.end AS window_end",
        "symbol",
        "average_price",
        "total_quantity",
        "total_trades",
    )

    connection = None

    try:
        connection = get_snowflake_connection()

        with connection.cursor() as cursor:
            cursor.execute(f"""
                CREATE TEMPORARY TABLE IF NOT EXISTS {STAGE_TABLE} (
                    WINDOW_START TIMESTAMP_NTZ,
                    WINDOW_END TIMESTAMP_NTZ,
                    SYMBOL VARCHAR(10),
                    AVERAGE_PRICE FLOAT,
                    TOTAL_QUANTITY NUMBER(38,0),
                    TOTAL_TRADES NUMBER(38,0)
                )
            """)

            cursor.execute(f"TRUNCATE TABLE {STAGE_TABLE}")

            insert_sql = f"""
                INSERT INTO {STAGE_TABLE} (
                    WINDOW_START,
                    WINDOW_END,
                    SYMBOL,
                    AVERAGE_PRICE,
                    TOTAL_QUANTITY,
                    TOTAL_TRADES
                )
                VALUES (%s, %s, %s, %s, %s, %s)
            """

            rows = []

            for row in flattened_df.toLocalIterator():
                rows.append((
                    row.window_start,
                    row.window_end,
                    row.symbol,
                    row.average_price,
                    row.total_quantity,
                    row.total_trades,
                ))

                if len(rows) >= BATCH_SIZE:
                    cursor.executemany(insert_sql, rows)
                    rows.clear()

            if rows:
                cursor.executemany(insert_sql, rows)

            cursor.execute(f"""
                MERGE INTO {TARGET_TABLE} AS target
                USING (
                    SELECT *
                    FROM {STAGE_TABLE}
                    QUALIFY ROW_NUMBER() OVER (
                        PARTITION BY WINDOW_START, SYMBOL
                        ORDER BY WINDOW_END DESC
                    ) = 1
                ) AS source
                ON target.WINDOW_START = source.WINDOW_START
                   AND target.SYMBOL = source.SYMBOL

                WHEN MATCHED THEN UPDATE SET
                    WINDOW_END = source.WINDOW_END,
                    AVERAGE_PRICE = source.AVERAGE_PRICE,
                    TOTAL_QUANTITY = source.TOTAL_QUANTITY,
                    TOTAL_TRADES = source.TOTAL_TRADES

                WHEN NOT MATCHED THEN INSERT (
                    WINDOW_START,
                    WINDOW_END,
                    SYMBOL,
                    AVERAGE_PRICE,
                    TOTAL_QUANTITY,
                    TOTAL_TRADES
                )
                VALUES (
                    source.WINDOW_START,
                    source.WINDOW_END,
                    source.SYMBOL,
                    source.AVERAGE_PRICE,
                    source.TOTAL_QUANTITY,
                    source.TOTAL_TRADES
                )
            """)

        connection.commit()

        logger.info(
            "Snowflake Gold batch %s committed successfully",
            batch_id,
        )

    except Exception:
        if connection:
            connection.rollback()

        logger.exception(
            "Snowflake Gold batch %s failed",
            batch_id,
        )
        raise

    finally:
        if connection:
            connection.close()


def start_snowflake_sink(
    spark,
    gold_path,
    checkpoint_path="data/checkpoints/snowflake_market_metrics",
):
    """
    Continuously read Gold Delta updates and deliver
    each micro-batch to Snowflake.
    """

    gold_stream = (
        spark.readStream
        .format("delta")
        .load(gold_path)
    )

    query = (
        gold_stream.writeStream
        .foreachBatch(write_gold_batch)
        .outputMode("append")
        .option("checkpointLocation", checkpoint_path)
        .queryName("atlas_snowflake_gold_sink")
        .start()
    )

    logger.info("Atlas Snowflake Gold sink started")
    logger.info("Gold source: %s", gold_path)
    logger.info("Checkpoint: %s", checkpoint_path)

    return query
