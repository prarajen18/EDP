import runpy
from unittest.mock import MagicMock, patch

import pytest

from bronze import ingest_bronze

SOURCE_PATH = "abfss://landing@storage.dfs.core.windows.net/customers"
TARGET_TABLE = "product_dev.raw.customers"


def test_ingestion_copies_source_with_full_data_and_schema_replacement() -> None:
    spark = MagicMock()

    ingest_bronze.run_ingestion(SOURCE_PATH, TARGET_TABLE, spark)

    spark.read.format.assert_called_once_with("delta")
    spark.read.format.return_value.load.assert_called_once_with(SOURCE_PATH)
    source = spark.read.format.return_value.load.return_value
    source.write.format.assert_called_once_with("delta")
    writer = source.write.format.return_value
    writer.mode.assert_called_once_with("overwrite")
    writer.mode.return_value.option.assert_called_once_with("overwriteSchema", "true")
    writer.mode.return_value.option.return_value.saveAsTable.assert_called_once_with(
        TARGET_TABLE
    )


@pytest.mark.parametrize(
    ("source_path", "target_table"),
    [
        ("", TARGET_TABLE),
        (" ", TARGET_TABLE),
        (SOURCE_PATH, ""),
        (SOURCE_PATH, "\t"),
    ],
)
def test_ingestion_rejects_empty_inputs_before_reading(
    source_path: str, target_table: str
) -> None:
    spark = MagicMock()

    with pytest.raises(ValueError, match="must not be empty"):
        ingest_bronze.run_ingestion(source_path, target_table, spark)

    assert spark.mock_calls == []


def test_ingestion_propagates_read_failure_without_writing() -> None:
    spark = MagicMock()
    reader = spark.read.format.return_value
    reader.load.side_effect = RuntimeError("Source read failed")

    with pytest.raises(RuntimeError, match="Source read failed"):
        ingest_bronze.run_ingestion(SOURCE_PATH, TARGET_TABLE, spark)

    reader.load.return_value.write.format.assert_not_called()


def test_ingestion_propagates_write_failure() -> None:
    spark = MagicMock()
    source = spark.read.format.return_value.load.return_value
    writer = source.write.format.return_value.mode.return_value.option.return_value
    writer.saveAsTable.side_effect = RuntimeError("Target write failed")

    with pytest.raises(RuntimeError, match="Target write failed"):
        ingest_bronze.run_ingestion(SOURCE_PATH, TARGET_TABLE, spark)


def test_cli_runs_ingestion() -> None:
    with (
        patch(
            "sys.argv",
            [
                "ingest_bronze.py",
                "--source-path",
                SOURCE_PATH,
                "--target-table",
                TARGET_TABLE,
            ],
        ),
        patch.object(ingest_bronze, "SparkSession") as session,
    ):
        ingest_bronze.main()

    spark = session.builder.getOrCreate.return_value
    spark.read.format.return_value.load.assert_called_once_with(SOURCE_PATH)
    source = spark.read.format.return_value.load.return_value
    writer = source.write.format.return_value.mode.return_value.option.return_value
    writer.saveAsTable.assert_called_once_with(TARGET_TABLE)


@pytest.mark.parametrize(
    "arguments",
    [[], ["--source-path", SOURCE_PATH], ["--target-table", TARGET_TABLE]],
)
def test_cli_requires_source_and_target(arguments: list[str]) -> None:
    with (
        patch("sys.argv", ["ingest_bronze.py", *arguments]),
        patch.object(ingest_bronze, "SparkSession") as session,
        pytest.raises(SystemExit) as error,
    ):
        ingest_bronze.main()

    assert error.value.code == 2
    session.builder.getOrCreate.assert_not_called()


def test_script_runs_directly_without_package_imports() -> None:
    with (
        patch(
            "sys.argv",
            [
                "ingest_bronze.py",
                "--source-path",
                SOURCE_PATH,
                "--target-table",
                TARGET_TABLE,
            ],
        ),
        patch("pyspark.sql.SparkSession") as session,
    ):
        runpy.run_path(ingest_bronze.__file__, run_name="__main__")

    spark = session.builder.getOrCreate.return_value
    spark.read.format.return_value.load.assert_called_once_with(SOURCE_PATH)
    source = spark.read.format.return_value.load.return_value
    writer = source.write.format.return_value.mode.return_value.option.return_value
    writer.saveAsTable.assert_called_once_with(TARGET_TABLE)
