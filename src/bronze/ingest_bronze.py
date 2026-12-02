"""Copy a source Delta table into a bronze/raw table using a full refresh."""

import argparse

from pyspark.sql import SparkSession


def run_ingestion(source_path: str, target_table: str, spark: SparkSession) -> None:
    """Replace the target data and schema with the current source snapshot."""
    if not source_path.strip() or not target_table.strip():
        raise ValueError("source_path and target_table must not be empty.")

    source = spark.read.format("delta").load(source_path)
    (
        source.write.format("delta")
        .mode("overwrite")
        .option("overwriteSchema", "true")
        .saveAsTable(target_table)
    )


def main() -> None:
    """Run the example on Databricks with an existing catalog and schema."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-path", required=True)
    parser.add_argument("--target-table", required=True)
    args = parser.parse_args()
    run_ingestion(
        args.source_path, args.target_table, SparkSession.builder.getOrCreate()
    )


if __name__ == "__main__":
    main()
