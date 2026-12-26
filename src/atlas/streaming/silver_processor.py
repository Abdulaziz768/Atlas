
import logging

from delta.tables import DeltaTable
from pyspark import StorageLevel
from pyspark.sql import DataFrame
from pyspark.sql.functions import (
    col,
    from_json,
    to_timestamp,
    when,
    concat_ws,
)
from pyspark.sql.types import (
    StructType,
    StructField,
    StringType,
    DoubleType,
    LongType,
)

from atlas.spark.session import create_spark_session


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BRONZE_PATH = (
    "s3a://atlas-raw-data-6304/delta/bronze/market_trades"
)

SILVER_PATH = (
    "s3a://atlas-raw-data-6304/delta/silver/market_trades"
)

QUARANTINE_PATH = (
    "s3a://atlas-raw-data-6304/delta/silver/quarantined_trades"
)

CHECKPOINT_PATH = "data/checkpoints/silver_market_trades"


TRADE_SCHEMA = StructType([
    StructField("symbol", StringType(), True),
    StructField("price", DoubleType(), True),
    StructField("size", LongType(), True),
    StructField("exchange", StringType(), True),
    StructField("trade_id", LongType(), True),
    StructField("event_timestamp", StringType(), True),
    StructField("ingestion_timestamp", StringType(), True),
    StructField("source", StringType(), True),
    StructField("feed", StringType(), True),
])


def upsert_delta(
    batch_df: DataFrame,
    target_path: str,
    merge_condition: str,
):
    """Insert only records that do not already exist in Delta."""

    if not DeltaTable.isDeltaTable(batch_df.sparkSession, target_path):
        (
            batch_df.write
            .format("delta")
            .mode("append")
            .save(target_path)
        )
        return

    target = DeltaTable.forPath(batch_df.sparkSession, target_path)

    (
        target.alias("target")
        .merge(
            batch_df.alias("source"),
            merge_condition,
        )
        .whenNotMatchedInsertAll()
        .execute()
    )


def process_batch(batch_df: DataFrame, batch_id: int):
    """Validate, deduplicate and route each Bronze microbatch."""

    parsed = batch_df.withColumn(
        "trade",
        from_json(col("raw_payload"), TRADE_SCHEMA),
    )

    trades = parsed.select(
        col("kafka_topic"),
        col("kafka_partition"),
        col("kafka_offset"),
        col("raw_payload"),
        col("ingestion_date"),
        col("trade.symbol").alias("symbol"),
        col("trade.price").alias("price"),
        col("trade.size").alias("size"),
        col("trade.exchange").alias("exchange"),
        col("trade.trade_id").alias("trade_id"),
        to_timestamp(
            col("trade.event_timestamp")
        ).alias("event_timestamp"),
        col("ingestion_timestamp"),
        col("trade.source").alias("source"),
        col("trade.feed").alias("feed"),
    )

    trades.persist(StorageLevel.MEMORY_AND_DISK)

    classified = None
    valid_trades = None
    invalid_trades = None

    try:
        classified = trades.withColumn(
            "rejection_reason",
            concat_ws(
                "; ",
                when(col("symbol").isNull(), "missing_symbol"),
                when(col("price").isNull(), "invalid_price"),
                when(col("price") <= 0, "non_positive_price"),
                when(col("size").isNull(), "invalid_size"),
                when(col("size") <= 0, "non_positive_size"),
                when(col("trade_id").isNull(), "missing_trade_id"),
                when(
                    col("event_timestamp").isNull(),
                    "missing_or_invalid_event_timestamp",
                ),
            ),
        ).persist(StorageLevel.MEMORY_AND_DISK)

        valid_trades = (
            classified
            .filter(col("rejection_reason") == "")
            .drop("rejection_reason", "raw_payload")
            .dropDuplicates(["symbol", "trade_id"])
            .persist(StorageLevel.MEMORY_AND_DISK)
        )

        invalid_trades = (
            classified
            .filter(col("rejection_reason") != "")
            .dropDuplicates([
                "kafka_topic",
                "kafka_partition",
                "kafka_offset",
            ])
            .persist(StorageLevel.MEMORY_AND_DISK)
        )

        valid_count = valid_trades.count()
        invalid_count = invalid_trades.count()

        if valid_count > 0:
            upsert_delta(
                valid_trades,
                SILVER_PATH,
                """
                target.symbol = source.symbol
                AND target.trade_id = source.trade_id
                """,
            )

        if invalid_count > 0:
            upsert_delta(
                invalid_trades,
                QUARANTINE_PATH,
                """
                target.kafka_topic = source.kafka_topic
                AND target.kafka_partition = source.kafka_partition
                AND target.kafka_offset = source.kafka_offset
                """,
            )

        logger.info(
            "Processed Silver microbatch %s | valid=%s | invalid=%s",
            batch_id,
            valid_count,
            invalid_count,
        )

    finally:
        if valid_trades is not None:
            valid_trades.unpersist()

        if invalid_trades is not None:
            invalid_trades.unpersist()

        if classified is not None:
            classified.unpersist()

        trades.unpersist()


def start_silver(spark):
    """Start Silver processing using a shared Spark session."""

    bronze_stream = (
        spark.readStream
        .format("delta")
        .load(BRONZE_PATH)
    )

    query = (
        bronze_stream.writeStream
        .foreachBatch(process_batch)
        .option("checkpointLocation", CHECKPOINT_PATH)
        .start()
    )

    logger.info("Atlas Silver streaming processor started")
    logger.info("Silver destination: %s", SILVER_PATH)
    logger.info("Quarantine destination: %s", QUARANTINE_PATH)

    return query


def main():
    spark = create_spark_session(
        app_name="Atlas-Silver-Streaming",
        enable_delta=True,
    )

    spark.sparkContext.setLogLevel("WARN")

    query = start_silver(spark)

    while query.isActive:
        query.awaitTermination(10000)

        logger.info("Query active: %s", query.isActive)
        logger.info("Query status: %s", query.status)
        logger.info("Last progress: %s", query.lastProgress)


if __name__ == "__main__":
    main()
