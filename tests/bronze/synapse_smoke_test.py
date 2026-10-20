
# ======================================================================
# Cell 2
# ======================================================================
%run gdp/ingestion_framework/util

# ======================================================================
# Cell 3
# ======================================================================
import dataclasses

# ======================================================================
# Cell 4
# ======================================================================
class FakeFileSystemHelper(FileSystemHelper):
    """In-memory FileSystemHelper stand-in - no real storage account needed."""

    def __init__(self, existing_paths: set[str]) -> None:
        self._existing_paths = existing_paths

    def list_subdirectories(self, path: str) -> list[str]:
        return []  # not exercised by these checks

    def path_exists(self, path: str) -> bool:
        return path in self._existing_paths


def _config(source_resolved_path: str = "abfss://c@acct/data") -> SourceConfig:
    """Build a minimal SourceConfig for tests - resolved_path is set
    directly here (no PathResolver needed) since these checks never
    resolve a real StorageConnector path.
    """
    return SourceConfig(
        source_name="test_source",
        source=SourceLocation(
            linked_service="x", container_name="c", storage_path="data",
            resolved_path=source_resolved_path, expected_layout=SourceLayout.DATED_PLAIN_FILES,
        ),
        archive=StorageLocation(
            linked_service="x", container_name="c", storage_path="archive/test_source",
            resolved_path="abfss://c@acct/archive/test_source",
        ),
        target=TargetLocation(
            linked_service="x", container_name="c", storage_path="bronze/test_source",
            resolved_path="abfss://c@acct/bronze/test_source",
        ),
    )

# ======================================================================
# Cell 5
# ======================================================================
# --- Check 1: root-partitioned Delta detection ---
config = _config()
fs = FakeFileSystemHelper(existing_paths={f"{config.source.resolved_path}/_delta_log"})
layout = SourceLayoutDetector(fs).detect_dated_layout(config, sample_partition="load_dt=2026-09-10")
assert layout is SourceLayout.ROOT_PARTITIONED_DELTA, f"Expected ROOT_PARTITIONED_DELTA, got {layout}"
print("PASS: root-partitioned Delta detection")

# --- Check 2: per-partition Delta detection ---
config = _config()
partition_path = f"{config.source.resolved_path}/load_dt=2026-09-10"
fs = FakeFileSystemHelper(existing_paths={f"{partition_path}/_delta_log"})
layout = SourceLayoutDetector(fs).detect_dated_layout(config, sample_partition="load_dt=2026-09-10")
assert layout is SourceLayout.PER_PARTITION_DELTA, f"Expected PER_PARTITION_DELTA, got {layout}"
print("PASS: per-partition Delta detection")

# --- Check 3: dated plain files detection ---
config = _config()
fs = FakeFileSystemHelper(existing_paths=set())
layout = SourceLayoutDetector(fs).detect_dated_layout(config, sample_partition="load_dt=2026-09-10")
assert layout is SourceLayout.DATED_PLAIN_FILES, f"Expected DATED_PLAIN_FILES, got {layout}"
print("PASS: dated plain files detection")

# --- Check 4: flat Delta detection ---
config = _config()
fs = FakeFileSystemHelper(existing_paths={f"{config.source.resolved_path}/_delta_log"})
layout = SourceLayoutDetector(fs).detect_flat_layout(config)
assert layout is SourceLayout.FLAT_DELTA, f"Expected FLAT_DELTA, got {layout}"
print("PASS: flat Delta detection")

# --- Check 5: flat files detection ---
config = _config()
fs = FakeFileSystemHelper(existing_paths=set())
layout = SourceLayoutDetector(fs).detect_flat_layout(config)
assert layout is SourceLayout.FLAT_FILES, f"Expected FLAT_FILES, got {layout}"
print("PASS: flat files detection")

print("All layout detection checks passed.")

# --- Check 6: a valid config passes validation cleanly ---
config = _config()
validate_source_config(config)  # should not raise
print("PASS: valid config passes validation")

# --- Check 7: an invalid config reports every problem at once, not just the first ---
# Each bad value lives in the section it belongs to - source_name is the
# only field on SourceConfig itself, the other two are nested.
good = _config()
bad_config = dataclasses.replace(
    good,
    source_name="",  # empty required field
    source=dataclasses.replace(good.source, file_format=""),  # empty required field
    target=dataclasses.replace(good.target, target_file_size_mb=-10),  # must be positive
)
try:
    validate_source_config(bad_config)
    raise AssertionError("Expected ConfigValidationError, but no exception was raised")
except ConfigValidationError as e:
    assert len(e.errors) == 3, f"Expected 3 errors, got {len(e.errors)}: {e.errors}"
    print("PASS: invalid config reports all 3 problems at once:")
    for err in e.errors:
        print(f"  - {err}")


# --- Checks 8-10: building the config from the pipeline's dict ---
class FakeResolver:
    """Stand-in for PathResolver - no real storage connection needed."""

    def resolve(self, location) -> str:
        return f"abfss://{location.container_name}@acct/{location.storage_path}"


def _raw_config() -> dict:
    """A valid config dict, shaped like the pipeline's source_config."""
    return {
        "source_name": "test_source",
        "source": {"linked_service": "ls", "container_name": "c", "storage_path": "src",
                   "expected_layout": "dated_plain_files"},
        "archive": {"linked_service": "ls", "container_name": "c", "storage_path": "arch"},
        "target": {"linked_service": "ls", "container_name": "c", "storage_path": "bronze"},
    }


# Check 8: a valid dict builds, enums become real enum values, paths are filled in
built = build_source_config(_raw_config(), FakeResolver())
assert built.source.expected_layout is SourceLayout.DATED_PLAIN_FILES
assert built.target.resolved_path == "abfss://c@acct/bronze"
validate_source_config(built)
print("PASS: config dict builds and validates")

# Check 9: an unknown key is rejected with a message naming it
raw = _raw_config()
raw["target"]["target_file_size"] = 128  # typo on purpose
try:
    build_source_config(raw, FakeResolver())
    raise AssertionError("Expected ConfigValidationError for the unknown key")
except ConfigValidationError as e:
    assert "target_file_size" in str(e), str(e)
    print(f"PASS: unknown key rejected: {e}")

# Check 10: a bad enum value is rejected with the allowed values listed
raw = _raw_config()
raw["source"]["expected_layout"] = "dated_files"  # typo on purpose
try:
    build_source_config(raw, FakeResolver())
    raise AssertionError("Expected ConfigValidationError for the bad layout")
except ConfigValidationError as e:
    assert "dated_plain_files" in str(e), str(e)
    print(f"PASS: bad enum value rejected: {e}")

# Check 11: the config arrives as JSON text; bad text gives a clear error
import json
assert load_config_dict(json.dumps(_raw_config())) == _raw_config()
print("PASS: JSON text loads into a dict")

for bad_text, expected in [("", "empty"), ("{not json", "not valid JSON"), ("[1, 2]", "JSON object")]:
    try:
        load_config_dict(bad_text)
        raise AssertionError(f"Expected ConfigValidationError for {bad_text!r}")
    except ConfigValidationError as e:
        assert expected in str(e), str(e)
print("PASS: empty / broken / non-object JSON text rejected with a clear message")

print("All smoke checks passed.")
