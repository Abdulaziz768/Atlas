
import logging

from delta.tables import DeltaTable

from pyspark.sql.types import (
    StructType,
    StructField,
    StringType,
    IntegerType,
    LongType,
    TimestampType,
    DateType,
    DoubleType,
)

from atlas.spark.session import create_spark_session

from atlas.streaming.bronze_writer import (
    BRONZE_PATH,
    start_bronze,
)

from atlas.streaming.silver_processor import (
    SILVER_PATH,
    start_silver,
)

from atlas.streaming.gold_aggregator import (
    GOLD_PATH,
    start_gold,
)

from atlas.streaming.snowflake_sink import start_snowflake_sink


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


BRONZE_SCHEMA = StructType([
    StructField("kafka_key", StringType(), True),
    StructField("raw_payload", StringType(), True),
    StructField("kafka_topic", StringType(), True),
    StructField("kafka_partition", IntegerType(), True),
    StructField("kafka_offset", LongType(), True),
    StructField("kafka_timestamp", TimestampType(), True),
    StructField("ingestion_timestamp", TimestampType(), True),
    StructField("ingestion_date", DateType(), True),
])


SILVER_SCHEMA = StructType([
    StructField("kafka_topic", StringType(), True),
    StructField("kafka_partition", IntegerType(), True),
    StructField("kafka_offset", LongType(), True),
    StructField("ingestion_date", DateType(), True),
    StructField("symbol", StringType(), True),
    StructField("price", DoubleType(), True),
    StructField("size", LongType(), True),
    StructField("exchange", StringType(), True),
    StructField("trade_id", LongType(), True),
    StructField("event_timestamp", TimestampType(), True),
    StructField("ingestion_timestamp", TimestampType(), True),
    StructField("source", StringType(), True),
    StructField("feed", StringType(), True),
])


def ensure_delta_table(spark, path, schema):
    """Create an empty Delta table only when it does not exist."""

    if DeltaTable.isDeltaTable(spark, path):
        logger.info("Existing Delta table found: %s", path)
        return

    logger.info("Initializing empty Delta table: %s", path)

    empty_df = spark.createDataFrame([], schema)

    (
        empty_df.write
        .format("delta")
        .mode("errorifexists")
        .save(path)
    )

    logger.info("Initialized Delta table: %s", path)


def main():
    spark = create_spark_session(
        app_name="Atlas-Streaming",
        enable_kafka=True,
        enable_delta=True,
    )

    spark.sparkContext.setLogLevel("WARN")

    queries = []

    try:
        # Initialize upstream Delta tables before starting readers.
        ensure_delta_table(spark, BRONZE_PATH, BRONZE_SCHEMA)
        ensure_delta_table(spark, SILVER_PATH, SILVER_SCHEMA)

        # Start Bronze: Kafka -> Bronze Delta.
        logger.info("Starting Atlas Bronze...")
        bronze_query = start_bronze(spark)
        queries.append(bronze_query)

        # Start Silver: Bronze -> validated Silver Delta.
        logger.info("Starting Atlas Silver...")
        silver_query = start_silver(spark)
        queries.append(silver_query)

        # Start Gold: Silver -> aggregated Gold Delta.
        logger.info("Starting Atlas Gold...")
        gold_query = start_gold(spark)
        queries.append(gold_query)

        # Start Snowflake sink: Gold Delta -> Snowflake.
        logger.info("Starting Atlas Snowflake sink...")
        snowflake_query = start_snowflake_sink(
            spark,
            gold_path=GOLD_PATH,
            checkpoint_path="data/checkpoints/snowflake_market_metrics",
        )
        queries.append(snowflake_query)

        logger.info(
            "Atlas streaming is running. Active queries: %s",
            len(spark.streams.active),
        )

        # Monitor all four streaming queries.
        while True:
            spark.streams.awaitAnyTermination(10000)

            for query in queries:
                if not query.isActive:
                    exception = query.exception()

                    if exception:
                        raise RuntimeError(
                            "Atlas streaming query failed: "
                            f"{query.name}"
                        ) from exception

                    raise RuntimeError(
                        "Atlas streaming query stopped unexpectedly: "
                        f"{query.name}"
                    )

    except KeyboardInterrupt:
        logger.info("Atlas streaming shutdown requested")

    finally:
        logger.info("Stopping Atlas streaming queries...")

        for query in queries:
            if query.isActive:
                query.stop()

        spark.stop()

        logger.info("Atlas streaming application stopped")


if __name__ == "__main__":
    main()
