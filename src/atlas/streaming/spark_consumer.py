
import logging

from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    from_json,
    col,
    avg,
    count,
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


def main():
    spark = create_spark_session(
        app_name="Atlas-Kafka-Streaming",
        enable_kafka=True,
    )
        
    spark.sparkContext.setLogLevel("WARN")

    # Define the structure of Alpaca trade messages.
    trade_schema = StructType([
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

    # Read events from Kafka.
    kafka_stream = (
        spark.readStream
        .format("kafka")
        .option("kafka.bootstrap.servers", "localhost:9092")
        .option("subscribe", "atlas.market.prices")
        .option("startingOffsets", "earliest")
        .load()
    )

    # Parse JSON stored in Kafka's value column.
    parsed_trades = kafka_stream.select(
        from_json(
            col("value").cast("string"),
            trade_schema,
        ).alias("trade")
    )

    # Extract fields into individual DataFrame columns.
    trades = parsed_trades.select(
        col("trade.symbol").alias("symbol"),
        col("trade.price").alias("price"),
        col("trade.size").alias("size"),
        col("trade.exchange").alias("exchange"),
        col("trade.trade_id").alias("trade_id"),
        col("trade.event_timestamp").alias("trade_timestamp"),
        col("trade.ingestion_timestamp").alias("ingestion_timestamp"),
    )
    # Remove invalid records.
    valid_trades = trades.filter(
        col("symbol").isNotNull()
        & col("price").isNotNull()
        & (col("price") > 0)
    )

    # Aggregate trade data per stock symbol.
    aggregated_trades = (
        valid_trades
        .groupBy("symbol")
        .agg(
            avg("price").alias("average_price"),
            count("*").alias("total_trades"),
        )
    )

    # Write aggregated results to the console.
    query = (
        aggregated_trades.writeStream
        .format("console")
        .outputMode("complete")
        .option("truncate", "false")
        .option(
            "checkpointLocation",
            "/tmp/atlas-spark-agg-checkpoint",
        )
        .start()
    )

    logger.info("Atlas aggregation streaming query started")

    query.awaitTermination()


if __name__ == "__main__":
    main()
