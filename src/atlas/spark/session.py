
from pyspark.sql import SparkSession


def create_spark_session(
    app_name: str = "Atlas",
    enable_kafka: bool = False,
    enable_delta: bool = False,
) -> SparkSession:

    packages = [
        "org.apache.spark:spark-hadoop-cloud_2.13:4.2.0",
    ]

    if enable_kafka:
        packages.append(
            "org.apache.spark:spark-sql-kafka-0-10_2.13:4.2.0"
        )

    builder = (
        SparkSession.builder
        .appName(app_name)
        .config("spark.jars.packages", ",".join(packages))
        .config(
            "spark.hadoop.fs.s3a.aws.credentials.provider",
            "org.apache.hadoop.fs.s3a.auth.ProfileAWSCredentialsProvider",
        )
        .config(
            "spark.hadoop.fs.s3a.aws.credentials.profile",
            "default",
        )
        .config("spark.ui.enabled", "true")
        .config("spark.ui.port", "4040")
        .config("spark.sql.shuffle.partitions", "3")
    )

    if enable_delta:
        packages.append(
            "io.delta:delta-spark_2.13:4.4.0"
        )

        builder = (
            builder
            .config("spark.jars.packages", ",".join(packages))
            .config(
                "spark.sql.extensions",
                "io.delta.sql.DeltaSparkSessionExtension",
            )
            .config(
                "spark.sql.catalog.spark_catalog",
                "org.apache.spark.sql.delta.catalog.DeltaCatalog",
            )
        )

    return builder.getOrCreate()
