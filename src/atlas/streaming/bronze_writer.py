
import logging

from pyspark.sql.functions import col, current_timestamp, to_date

from atlas.config.settings import (
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_TOPIC,
)
from atlas.spark.session import create_spark_session


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BRONZE_PATH = (
    "s3a://atlas-raw-data-6304/delta/bronze/market_trades"
)

CHECKPOINT_PATH = "data/checkpoints/bronze_market_trades"


def start_bronze(spark):
    """Start the Bronze streaming query using a shared Spark session."""

    kafka_stream = (
        spark.readStream
        .format("kafka")
        .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP_SERVERS)
        .option("subscribe", KAFKA_TOPIC)
        .option("startingOffsets", "earliest")
        .load()
    )

    bronze_events = (
        kafka_stream.select(
            col("key").cast("string").alias("kafka_key"),
            col("value").cast("string").alias("raw_payload"),
            col("topic").alias("kafka_topic"),
            col("partition").alias("kafka_partition"),
            col("offset").alias("kafka_offset"),
            col("timestamp").alias("kafka_timestamp"),
            current_timestamp().alias("ingestion_timestamp"),
        )
        .withColumn(
            "ingestion_date",
            to_date(col("ingestion_timestamp")),
        )
    )

    query = (
        bronze_events.writeStream
        .format("delta")
        .outputMode("append")
        .option("checkpointLocation", CHECKPOINT_PATH)
        .partitionBy("ingestion_date")
        .start(BRONZE_PATH)
    )

    logger.info("Atlas Bronze streaming pipeline started")
    logger.info("Bronze destination: %s", BRONZE_PATH)

    return query


def main():
    spark = create_spark_session(
        app_name="Atlas-Bronze-Streaming",
        enable_kafka=True,
        enable_delta=True,
    )

    spark.sparkContext.setLogLevel("WARN")

    query = start_bronze(spark)
    query.awaitTermination()


if __name__ == "__main__":
    main()
