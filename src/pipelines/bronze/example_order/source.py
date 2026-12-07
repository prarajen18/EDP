"""Generate deterministic, fictitious order records for the example."""

from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pyspark.sql import DataFrame, SparkSession


def generate(spark: "SparkSession") -> dict[str, "DataFrame"]:
    """Create the deterministic synthetic orders output.

    Args:
        spark: Active Spark session used to construct the DataFrame.

    Returns:
        Mapping containing the `orders` full-snapshot DataFrame.
    """
    return {
        "orders": spark.createDataFrame(
            [
                ("o1", "u1", Decimal("12.50")),
                ("o2", "u1", Decimal("7.50")),
                ("o3", "u2", Decimal("5.00")),
            ],
            "order_id STRING, user_id STRING, amount DECIMAL(18,2)",
        )
    }
