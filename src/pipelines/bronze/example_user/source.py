"""Generate deterministic, fictitious user records for the example."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pyspark.sql import DataFrame, SparkSession


def generate(spark: "SparkSession") -> dict[str, "DataFrame"]:
    """Create the deterministic synthetic users output.

    Args:
        spark: Active Spark session used to construct the DataFrame.

    Returns:
        Mapping containing the `users` full-snapshot DataFrame.
    """
    return {
        "users": spark.createDataFrame(
            [("u1", "Example User One"), ("u2", "Example User Two")],
            "user_id STRING, user_name STRING",
        )
    }
