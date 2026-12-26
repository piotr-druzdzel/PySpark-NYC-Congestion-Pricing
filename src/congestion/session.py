"""One place for the Spark settings, so that the tests and the real run use the same ones."""

import os

from pyspark.sql import SparkSession


def start(cores: str | None = None, memory: str | None = None) -> SparkSession:
    """A local session. On a cluster, spark-submit provides the master and the memory instead."""
    builder = (
        SparkSession.builder.appName("congestion")
        # The files hold New York clock time without a time zone. It must never be shifted.
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        .config("spark.sql.parquet.compression.codec", "zstd")
        # Adaptive execution merges small partitions after a shuffle, so a generous number costs nothing.
        .config("spark.sql.adaptive.enabled", "true")
        .config("spark.sql.shuffle.partitions", "64")
        .config("spark.sql.files.maxPartitionBytes", "64m")
        .config("spark.ui.showConsoleProgress", "false")
    )
    if "SPARK_MASTER" not in os.environ:
        builder = (
            builder.master(f"local[{cores or os.environ.get('CONGESTION_CORES', '*')}]")
            .config("spark.driver.memory", memory or os.environ.get("CONGESTION_MEMORY", "8g"))
            .config("spark.driver.bindAddress", "127.0.0.1")
            .config("spark.driver.host", "127.0.0.1")
        )
    session = builder.getOrCreate()
    session.sparkContext.setLogLevel("ERROR")
    return session
