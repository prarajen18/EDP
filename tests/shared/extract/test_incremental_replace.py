from unittest.mock import MagicMock

import pytest

from shared.extract.models import (
    DatasetConfig,
    SourceLocation,
    TargetLocation,
)
from runtime import RunParameters
from constants import TargetType


class RecordingWriter:
    """Record the observable Delta write strategy."""

    def __init__(self):
        self.write_mode = ""
        self.options = {}
        self.destination = ""

    def format(self, _name):
        return self

    def partitionBy(self, _column):
        return self

    def mode(self, value):
        self.write_mode = value
        return self

    def option(self, key, value):
        self.options[key] = value
        return self

    def saveAsTable(self, path):
        self.destination = path


def config(watermark_column=""):
    return DatasetConfig(
        source_name="s",
        source=SourceLocation(
            storage_path="p",
            is_full_snapshot=False,
            watermark_column=watermark_column,
            resolved_path="x",
        ),
        target=TargetLocation(
            "t", table_name="bronze_s", validate_schema_drift=False, resolved_path="t"
        ),
        namespace="`product`.`data`",
    )


def test_retry_replaces_the_same_day(extract_modules):
    extractor_module, _ = extract_modules
    writer = RecordingWriter()
    frame = MagicMock()
    frame.write = writer
    extractor = extractor_module.DatasetExtractor(MagicMock(), MagicMock(), MagicMock())
    extractor._append_incremental(config(), frame, "2026-10-13")
    assert writer.write_mode == "overwrite"
    assert writer.options["replaceWhere"] == "`load_dt` = '2026-10-13'"
    assert writer.options["mergeSchema"] == "true"
    assert writer.destination == "`product`.`data`.`bronze_s`"
    assert writer.options["path"] == "t"


def test_watermark_appends_only_filtered_rows(extract_modules):
    extractor_module, _ = extract_modules
    writer = RecordingWriter()
    frame = MagicMock()
    frame.write = writer
    extractor = extractor_module.DatasetExtractor(MagicMock(), MagicMock(), MagicMock())
    extractor._append_incremental(config("updated_at"), frame, "2026-10-13")
    assert writer.write_mode == "append"
    assert "replaceWhere" not in writer.options


@pytest.mark.parametrize("table_type", TargetType)
def test_table_loader_distinguishes_managed_and_external_targets(
    extract_modules, table_type
):
    extractor_module, _ = extract_modules
    dataset = config()
    dataset.target.table_type = table_type
    if table_type is TargetType.MANAGED:
        dataset.target.resolved_path = ""
    writer = RecordingWriter()
    extractor_module.DatasetExtractor._load_table(dataset, writer)
    assert writer.destination == dataset.table_name
    assert ("path" in writer.options) == (table_type is TargetType.EXTERNAL)


def test_extraction_audit_timestamp_uses_extract_name(extract_modules):
    extractor_module, _ = extract_modules
    source = MagicMock()
    source.withColumn.return_value = source
    extractor_module.DatasetExtractor._add_audit_columns(
        config(), source, "2026-10-13", "batch"
    )
    columns = [call.args[0] for call in source.withColumn.call_args_list]
    assert "extract_timestamp" in columns
    assert "ingestion_timestamp" not in columns


def test_write_metrics_are_read_after_the_table_commit(extract_modules):
    extractor_module, _ = extract_modules
    spark = MagicMock()
    extractor = extractor_module.DatasetExtractor(spark, MagicMock(), MagicMock())
    effects = []
    extractor._row_count_from_last_write = lambda _: effects.append("metrics") or 5
    extractor._append_incremental = lambda *args: effects.append("write")
    count = extractor._write_dataset(
        config(), "load_dt=2026-10-13", MagicMock(), "batch"
    )
    assert count == 5
    assert effects == ["write", "metrics"]


def test_watermark_read_applies_both_window_bounds_and_previous_max(extract_modules):
    extractor_module, _ = extract_modules
    spark = MagicMock()
    extractor = extractor_module.DatasetExtractor(spark, MagicMock(), MagicMock())
    parameters = RunParameters.from_strings(
        "2026-11-25T00:00:00Z", "2026-11-26T00:00:00Z", "batch"
    )
    previous_max = "2026-11-25T03:00:00Z"
    extractor._get_target_watermark_max = lambda _: previous_max
    watermark = extractor_module.F.col.return_value.cast.return_value
    watermark.__ge__.return_value = MagicMock()
    watermark.__lt__.return_value = MagicMock()
    watermark.__gt__.return_value = MagicMock()
    extractor._read_source_by_watermark(config("updated_at"), parameters)
    literals = [call.args[0] for call in extractor_module.F.lit.call_args_list]
    assert literals == [parameters.window_start, parameters.window_end, previous_max]
    watermark.__ge__.assert_called_once()
    watermark.__lt__.assert_called_once()
    watermark.__gt__.assert_called_once()


def test_schema_rejection_prevents_data_writes(extract_modules):
    extractor_module, _ = extract_modules
    extractor = extractor_module.DatasetExtractor(MagicMock(), MagicMock(), MagicMock())
    parameters = RunParameters.from_strings(
        "2026-11-25T00:00:00Z", "2026-11-26T00:00:00Z", "batch"
    )
    source = config()
    source.target.validate_schema_drift = True
    frame = MagicMock()
    extractor._read_source = MagicMock(return_value=frame)
    extractor._validate_target = MagicMock()
    extractor._add_audit_columns = MagicMock(return_value=frame)
    extractor._check_schema_drift = MagicMock(
        side_effect=RuntimeError("schema rejected")
    )
    with pytest.raises(RuntimeError, match="schema rejected"):
        extractor.extract_partition(
            source, "load_dt=2026-11-25", source.source.expected_layout, parameters
        )
    assert frame.write.method_calls == []


def test_every_attempt_reads_the_source_and_writes_only_bronze(extract_modules):
    extractor_module, _ = extract_modules
    spark = MagicMock()
    extractor = extractor_module.DatasetExtractor(spark, MagicMock(), MagicMock())
    parameters = RunParameters.from_strings(
        "2026-11-25T00:00:00Z", "2026-11-26T00:00:00Z", "same_batch"
    )
    frames = [MagicMock(), MagicMock()]
    extractor._read_source = MagicMock(side_effect=frames)
    extractor._validate_target = MagicMock()
    extractor._write_dataset = MagicMock(return_value=5)
    source = config()
    for frame in frames:
        rows = extractor.extract_partition(
            source, "load_dt=2026-11-25", source.source.expected_layout, parameters
        )
        assert rows == 5
        assert extractor._write_dataset.call_args.args[2] is frame
    assert extractor._read_source.call_count == 2
    assert spark.mock_calls == []
    extractor_module.DeltaTable.isDeltaTable.assert_not_called()


def test_watermark_retry_recomputes_the_committed_watermark(extract_modules):
    extractor_module, _ = extract_modules
    spark = MagicMock()
    extractor = extractor_module.DatasetExtractor(spark, MagicMock(), MagicMock())
    parameters = RunParameters.from_strings(
        "2026-11-25T00:00:00Z", "2026-11-26T00:00:00Z", "same_batch"
    )
    previous_max = "2026-11-25T03:00:00Z"
    extractor._get_target_watermark_max = MagicMock(side_effect=[None, previous_max])
    extractor._validate_target = MagicMock()
    watermark = extractor_module.F.col.return_value.cast.return_value
    for comparison in (watermark.__ge__, watermark.__lt__, watermark.__gt__):
        comparison.return_value = MagicMock()
    extractor._write_dataset = MagicMock(return_value=0)
    source = config("updated_at")
    for _ in range(2):
        assert (
            extractor.extract_partition(
                source, "load_dt=2026-11-25", source.source.expected_layout, parameters
            )
            == 0
        )
    assert extractor._get_target_watermark_max.call_count == 2
    assert [call.args[0] for call in extractor_module.F.lit.call_args_list] == [
        parameters.window_start,
        parameters.window_end,
        parameters.window_start,
        parameters.window_end,
        previous_max,
    ]
