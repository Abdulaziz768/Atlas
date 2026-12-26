
import logging

from pyspark.sql.functions import (
    avg,
    col,
    count,
    sum,
    window,
)

from atlas.spark.session import create_spark_session


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SILVER_PATH = (
    "s3a://atlas-raw-data-6304/delta/silver/market_trades"
)

GOLD_PATH = (
    "s3a://atlas-raw-data-6304/delta/gold/market_metrics"
)

CHECKPOINT_PATH = "data/checkpoints/gold_market_metrics"


def start_gold(spark):
    """Start Gold aggregation using a shared Spark session."""

    silver_stream = (
        spark.readStream
        .format("delta")
        .load(SILVER_PATH)
    )

    gold_metrics = (
        silver_stream
        .withWatermark("event_timestamp", "10 minutes")
        .groupBy(
            window(col("event_timestamp"), "1 minute"),
            col("symbol"),
        )
        .agg(
            avg("price").alias("average_price"),
            sum("size").alias("total_quantity"),
            count("*").alias("total_trades"),
        )
    )

    query = (
        gold_metrics.writeStream
        .format("delta")
        .outputMode("append")
        .option("checkpointLocation", CHECKPOINT_PATH)
        .start(GOLD_PATH)
    )

    logger.info("Atlas Gold streaming processor started")
    logger.info("Gold destination: %s", GOLD_PATH)

    return query


def main():
    spark = create_spark_session(
        app_name="Atlas-Gold-Streaming",
        enable_delta=True,
    )

    spark.sparkContext.setLogLevel("WARN")

    query = start_gold(spark)
    query.awaitTermination()


if __name__ == "__main__":
    main()
