from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from shared.extract.models import (
    DatasetConfig,
    SourceLayout,
    SourceLocation,
    TargetLocation,
)
from runtime import RunParameters


def config():
    return DatasetConfig(
        "source",
        SourceLocation("source", resolved_path="source/path"),
        TargetLocation(
            "bronze", table_name="bronze_source", resolved_path="bronze/path"
        ),
    )


@pytest.mark.parametrize(
    "layout,format_name,path",
    [
        (SourceLayout.ROOT_PARTITIONED_DELTA, "delta", "source/path"),
        (SourceLayout.PER_PARTITION_DELTA, "delta", "source/path/load_dt=2026-11-25"),
        (SourceLayout.DATED_PLAIN_FILES, "parquet", "source/path/load_dt=2026-11-25"),
        (SourceLayout.FLAT_DELTA, "delta", "source/path"),
        (SourceLayout.FLAT_FILES, "parquet", "source/path"),
    ],
)
def test_supported_layouts_read_the_correct_source(
    extract_modules, layout, format_name, path
):
    module, _ = extract_modules
    spark = MagicMock()
    extractor = module.DatasetExtractor(spark, MagicMock(), MagicMock())
    parameters = RunParameters.from_strings(
        "2026-11-25T00:00:00Z", "2026-11-26T00:00:00Z", "batch"
    )
    extractor._read_source(config(), "load_dt=2026-11-25", layout, parameters)
    spark.read.format.assert_called_once_with(format_name)
    reader = spark.read.format.return_value
    if layout in {SourceLayout.DATED_PLAIN_FILES, SourceLayout.FLAT_FILES}:
        reader.option.assert_called_once_with("recursiveFileLookup", "true")
        reader = reader.option.return_value
    reader.load.assert_called_once_with(path)


@pytest.mark.parametrize(
    "fields", [[("id", "long")], [("id", "string"), ("value", "long")]]
)
def test_breaking_schema_changes_fail(extract_modules, fields):
    module, _ = extract_modules
    spark = MagicMock()
    module.DeltaTable.isDeltaTable.return_value = True
    spark.table.return_value.schema.fields = [
        SimpleNamespace(name="id", dataType="long"),
        SimpleNamespace(name="value", dataType="long"),
    ]
    incoming = MagicMock()
    incoming.schema.fields = [
        SimpleNamespace(name=name, dataType=data_type) for name, data_type in fields
    ]
    extractor = module.DatasetExtractor(spark, MagicMock(), MagicMock())
    with pytest.raises(RuntimeError, match="Breaking schema change"):
        extractor._check_schema_drift(config(), incoming)


def test_new_schema_columns_warn_without_failing(extract_modules):
    module, _ = extract_modules
    spark = MagicMock()
    logger = MagicMock()
    module.DeltaTable.isDeltaTable.return_value = True
    spark.table.return_value.schema.fields = [
        SimpleNamespace(name="id", dataType="long"),
    ]
    incoming = MagicMock()
    incoming.schema.fields = [
        SimpleNamespace(name="id", dataType="long"),
        SimpleNamespace(name="extra", dataType="string"),
    ]
    module.DatasetExtractor(spark, MagicMock(), logger)._check_schema_drift(
        config(), incoming
    )
    logger.warning.assert_called_once()


def test_watermark_maximum_is_a_timestamp_not_a_lexical_string(extract_modules):
    module, _ = extract_modules
    spark = MagicMock()
    module.DeltaTable.isDeltaTable.return_value = True
    expected = datetime(2026, 11, 25, tzinfo=timezone.utc)
    spark.table.return_value.agg.return_value.collect.return_value = [(expected,)]
    source = config()
    source.source.watermark_column = "updated_at"
    actual = module.DatasetExtractor(
        spark, MagicMock(), MagicMock()
    )._get_target_watermark_max(source)
    assert actual == expected
    module.F.col.return_value.cast.assert_called_with("timestamp")


def test_missing_write_metrics_do_not_report_zero_rows(extract_modules):
    module, _ = extract_modules
    module.DeltaTable.forName.return_value.history.return_value.select.return_value.collect.return_value = [
        {"operationMetrics": {}}
    ]
    with pytest.raises(KeyError, match="numOutputRows"):
        module.DatasetExtractor(
            MagicMock(), MagicMock(), MagicMock()
        )._row_count_from_last_write("bronze/path")


def test_managed_delta_source_uses_unity_catalog_not_a_storage_path(
    extract_modules, run_parameters
):
    module, _ = extract_modules
    spark = MagicMock()
    source = config()
    source.source.table_name = "`upstream`.`source_data`.`orders`"
    source.source.resolved_path = ""
    module.DatasetExtractor(spark, MagicMock(), MagicMock())._read_source(
        source, "load_dt=2026-11-25", SourceLayout.TABLE_DELTA, run_parameters
    )
    module.DeltaTable.forName.assert_called_once_with(spark, source.source.table_name)
    module.DeltaTable.forName.return_value.toDF.assert_called_once()
    spark.read.format.assert_not_called()


def test_csv_reader_applies_packaged_options_and_schema(
    extract_modules, run_parameters
):
    module, _ = extract_modules
    spark = MagicMock()
    dataset = config()
    dataset.source.file_format = "csv"
    dataset.source.read_options = {"header": True, "delimiter": ";"}
    dataset.source.read_schema = "id STRING, value LONG"
    module.DatasetExtractor(spark, MagicMock(), MagicMock())._read_source(
        dataset, "load_dt=2026-11-25", SourceLayout.FLAT_FILES, run_parameters
    )
    reader = spark.read.format.return_value
    spark.read.format.assert_called_once_with("csv")
    reader.options.assert_called_once_with(header=True, delimiter=";")
    reader.options.return_value.schema.assert_called_once_with(
        dataset.source.read_schema
    )
    reader.options.return_value.schema.return_value.option.return_value.load.assert_called_once_with(
        dataset.source.resolved_path
    )


def test_existing_target_cannot_silently_change_managed_external_type(
    extract_modules,
):
    module, _ = extract_modules
    spark = MagicMock()
    spark.catalog.tableExists.return_value = True
    spark.catalog.getTable.return_value.tableType = "MANAGED"
    with pytest.raises(ValueError, match="different managed/external type"):
        module.DatasetExtractor(spark, MagicMock(), MagicMock())._validate_target(
            config()
        )


def test_existing_external_table_location_must_match_pipeline_settings(
    extract_modules,
):
    module, _ = extract_modules
    spark = MagicMock()
    spark.catalog.tableExists.return_value = True
    spark.catalog.getTable.return_value.tableType = "EXTERNAL"
    module.DeltaTable.forName.return_value.detail.return_value.select.return_value.first.return_value = {
        "location": "some/other/location"
    }
    with pytest.raises(ValueError, match="different storage location"):
        module.DatasetExtractor(spark, MagicMock(), MagicMock())._validate_target(
            config()
        )


def test_unity_catalog_watermark_read_honors_execution_window(
    extract_modules, run_parameters
):
    module, _ = extract_modules
    spark = MagicMock()
    spark.catalog.tableExists.return_value = False
    dataset = config()
    dataset.source.table_name = "`upstream`.`source_data`.`events`"
    dataset.source.watermark_column = "updated_at"
    dataset.source.is_full_snapshot = False
    column = module.F.col.return_value.cast.return_value
    for comparison in (column.__ge__, column.__lt__):
        comparison.return_value = MagicMock()
    module.DatasetExtractor(spark, MagicMock(), MagicMock())._read_source_by_watermark(
        dataset, run_parameters
    )
    module.DeltaTable.forName.assert_called_once_with(spark, dataset.source.table_name)
    assert [call.args[0] for call in module.F.lit.call_args_list] == [
        run_parameters.window_start,
        run_parameters.window_end,
    ]
    spark.read.format.assert_not_called()
