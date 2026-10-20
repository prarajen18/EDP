
# ======================================================================
# Cell 2
# ======================================================================
%run gdp/ingestion_framework/util

# ======================================================================
# Cell 3
# ======================================================================
class FakeFileSystemHelper(FileSystemHelper):
    """In-memory FileSystemHelper stand-in: no real storage account needed."""

    def __init__(self, existing_paths: set[str]) -> None:
        """Store the set of paths this fake will report as existing."""
        self._existing_paths = existing_paths

    def list_subdirectories(self, path: str) -> list[str]:
        """Not exercised by these tests - always returns []."""
        return []

    def path_exists(self, path: str) -> bool:
        """Return True if path is in the configured existing_paths set."""
        return path in self._existing_paths

# ======================================================================
# Cell 4
# ======================================================================
def _config(source_resolved_path: str = "abfss://c@acct/data") -> SourceConfig:
    """Build a minimal SourceConfig for tests.

    expected_layout is required but not consumed by the detector methods
    directly (only by the orchestrator's drift check), so any valid value
    works here. resolved_path is set directly (no PathResolver needed in
    these tests) since detection only ever reads config.source.resolved_path.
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


def test_detects_root_partitioned_delta():
    """A _delta_log at the source root means one partitioned Delta table."""
    config = _config()
    fs = FakeFileSystemHelper(existing_paths={f"{config.source.resolved_path}/_delta_log"})
    detector = SourceLayoutDetector(fs)

    layout = detector.detect_dated_layout(config, sample_partition="load_dt=2026-09-10")

    assert layout is SourceLayout.ROOT_PARTITIONED_DELTA


def test_detects_per_partition_delta():
    """A _delta_log inside the partition folder means a standalone table per day."""
    config = _config()
    partition_path = f"{config.source.resolved_path}/load_dt=2026-09-10"
    fs = FakeFileSystemHelper(existing_paths={f"{partition_path}/_delta_log"})
    detector = SourceLayoutDetector(fs)

    layout = detector.detect_dated_layout(config, sample_partition="load_dt=2026-09-10")

    assert layout is SourceLayout.PER_PARTITION_DELTA


def test_detects_dated_plain_files_when_no_delta_log_anywhere():
    """No _delta_log anywhere means plain files, not Delta."""
    config = _config()
    fs = FakeFileSystemHelper(existing_paths=set())
    detector = SourceLayoutDetector(fs)

    layout = detector.detect_dated_layout(config, sample_partition="load_dt=2026-09-10")

    assert layout is SourceLayout.DATED_PLAIN_FILES


def test_detects_flat_delta():
    """A _delta_log at the source root, with no sample partition involved,
    means a single continuously-current Delta table."""
    config = _config()
    fs = FakeFileSystemHelper(existing_paths={f"{config.source.resolved_path}/_delta_log"})
    detector = SourceLayoutDetector(fs)

    layout = detector.detect_flat_layout(config)

    assert layout is SourceLayout.FLAT_DELTA


def test_detects_flat_files():
    """No _delta_log at the source root means flat plain files."""
    config = _config()
    fs = FakeFileSystemHelper(existing_paths=set())
    detector = SourceLayoutDetector(fs)

    layout = detector.detect_flat_layout(config)

    assert layout is SourceLayout.FLAT_FILES
