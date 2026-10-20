
# ======================================================================
# Cell 2
# ======================================================================
import sys
from unittest.mock import MagicMock

for name in ["pyspark", "pyspark.sql", "pyspark.sql.functions", "pyspark.sql.types", "delta", "delta.tables"]:
    sys.modules.setdefault(name, MagicMock())

# ======================================================================
# Cell 3
# ======================================================================
%run gdp/ingestion_framework/bronze_ingestor

# ======================================================================
# Cell 4
# ======================================================================
%run gdp/ingestion_framework/util

# ======================================================================
# Cell 5
# ======================================================================
class RecordingWriter:
    """Stand-in for a Spark DataFrameWriter: remembers the mode and options."""

    def __init__(self) -> None:
        self.write_mode = ""
        self.options: dict[str, str] = {}

    def format(self, _name: str) -> "RecordingWriter":
        return self

    def partitionBy(self, _column: str) -> "RecordingWriter":
        return self

    def mode(self, value: str) -> "RecordingWriter":
        self.write_mode = value
        return self

    def option(self, key: str, value: str) -> "RecordingWriter":
        self.options[key] = value
        return self

    def save(self, _path: str) -> None:
        pass


def _config(watermark_column: str) -> SourceConfig:
    """Build an incremental source config, with or without a watermark."""
    return SourceConfig(
        source_name="s",
        source=SourceLocation(
            linked_service="l", container_name="c", storage_path="p",
            expected_layout=SourceLayout.DATED_PLAIN_FILES, is_full_snapshot=False,
            watermark_column=watermark_column, resolved_path="x",
        ),
        archive=StorageLocation("l", "c", "a", resolved_path="a"),
        target=TargetLocation("l", "c", "t", validate_schema_drift=False, resolved_path="t"),
    )


def _run(watermark_column: str) -> RecordingWriter:
    """Run an incremental write on a mock DataFrame and return the recorded writer."""
    writer = RecordingWriter()
    df = MagicMock()
    df.write = writer
    ingestor = BronzeIngestor(MagicMock(), MagicMock(), MagicMock())
    ingestor._append_incremental(_config(watermark_column), df, "2026-10-13")
    return writer


def test_dated_and_flat_replace_the_whole_day() -> None:
    writer = _run("")
    assert writer.write_mode == "overwrite"
    assert writer.options["replaceWhere"] == "load_dt = '2026-10-13'"
    assert writer.options["mergeSchema"] == "true"


def test_watermark_appends() -> None:
    writer = _run("updated_at")
    assert writer.write_mode == "append"
    assert "replaceWhere" not in writer.options
    assert writer.options["mergeSchema"] == "true"
