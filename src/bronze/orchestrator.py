
# ======================================================================
# Cell 2
# ======================================================================
from __future__ import annotations

from datetime import datetime, timezone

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
%run gdp/ingestion_framework/control_table

# ======================================================================
# Cell 6
# ======================================================================
class BronzeIngestionOrchestrator:
    def __init__(
        self,
        layout_detector: SourceLayoutDetector,
        bronze_ingestor: BronzeIngestor,
        control_table: LoadControlTable,
        logger,
    ) -> None:
        """Store the collaborators this orchestrator coordinates.

        Args:
            layout_detector: Detects a source's physical layout.
            bronze_ingestor: Reads/archives/writes a partition.
            control_table: Tracks (source, partition) success/failure.
            logger: AdpLogger or compatible - needs .warning() and .error().
        """
        self._layout_detector = layout_detector
        self._ingestor = bronze_ingestor
        self._control = control_table
        self._logger = logger

    def run(self, config: SourceConfig, run_date: str | None = None) -> None:
        """Process a source: watermark-driven, flat, or dated, in that
        priority order.

        Args:
            config: Source configuration.
            run_date: Required if config.source.watermark_column is set or
                config.source.expected_layout is a flat layout.

        Raises:
            ValueError: If run_date is required but not provided.
        """
        # Dispatch priority: watermark > flat > dated (see docstring above).
        if config.source.watermark_column:
            if not run_date:
                raise ValueError(
                    f"[{config.source_name}] run_date is required when watermark_column is set."
                )
            self._run_watermark(config, run_date)
        elif config.source.expected_layout in FLAT_LAYOUTS:
            if not run_date:
                raise ValueError(
                    f"[{config.source_name}] run_date is required for flat layout "
                    f"{config.source.expected_layout.value!r}."
                )
            self._run_flat(config, run_date)
        else:
            self._run_dated(config)

    def _run_watermark(self, config: SourceConfig, run_date: str) -> None:
        """Process a watermark-driven source.

        Always reprocesses on every run, and skips layout auto-detection
        entirely - the read is driven by comparing config.source.watermark_column
        against Bronze's max value, not by discovering partition folders.

        See Confluence: [PLACEHOLDER - orchestration design].

        Args:
            config: Source configuration.
            run_date: Used to derive this run's synthetic partition name.
        """
        partition_name = f"{config.source.partition_pattern}{run_date}"
        self._process_one(config, partition_name, config.source.expected_layout)

    def _run_dated(self, config: SourceConfig) -> None:
        """Discover and process partition folders for a dated source.

        Full-snapshot sources process only the latest partition; older new
        ones are skipped, not archived. Incremental sources process every
        new partition, oldest first. is_full_load ignores the control
        table's "already done" list.

        See Confluence: [PLACEHOLDER - orchestration design].

        Args:
            config: Source configuration.
        """
        if config.target.is_full_load:
            self._run_dated_full_load(config)
            return

        already_done = self._control.get_completed_partitions(config.source_name)
        new_partitions = self._ingestor.discover_new_partitions(config, already_done)

        if not new_partitions:
            print(f"[{config.source_name}] No new partitions to process.")
            return

        layout = self._detect_dated_layout(config, new_partitions[0])

        if config.source.is_full_snapshot:
            self._process_latest_only(config, already_done, new_partitions, layout)
        else:
            # Incremental: every new partition adds data, so process them all.
            for partition_name in new_partitions:
                self._process_one(config, partition_name, layout)

    def _run_dated_full_load(self, config: SourceConfig) -> None:
        """Reload: process only the latest partition, ignoring the done-list.

        Args:
            config: Source configuration.
        """
        available = self._ingestor.discover_new_partitions(config, already_done=set())
        if not available:
            print(f"[{config.source_name}] No partitions found at source for full load.")
            return

        latest = available[-1]  # discover_new_partitions returns oldest to newest
        layout = self._detect_dated_layout(config, latest)
        self._process_one(config, latest, layout)

    def _process_latest_only(
        self, config: SourceConfig, already_done: set[str], new_partitions: list[str],
        layout: SourceLayout,
    ) -> None:
        """Full snapshot: only the latest partition matters, so process just that one.

        Args:
            config: Source configuration.
            already_done: Partitions already recorded as successful.
            new_partitions: Newly discovered partitions, oldest to newest.
            layout: Layout to read them with.
        """
        # Compare against already_done + new_partitions combined, not
        # just new_partitions - otherwise a prior is_full_load run
        # (which skips "already done") could make this regress Bronze
        # back to older data. See module docstring.
        true_latest = self._ingestor.get_latest_partition(
            config, list(already_done | set(new_partitions))
        )
        if true_latest not in new_partitions:
            print(
                f"[{config.source_name}] {len(new_partitions)} newly discovered "
                f"partition(s) are all older than what's already processed "
                f"({true_latest}) - nothing to do."
            )
            return

        skipped = [p for p in new_partitions if p != true_latest]
        if skipped:
            print(
                f"[{config.source_name}] Skipping {len(skipped)} superseded full-snapshot "
                f"partition(s) ({skipped[0]}..{skipped[-1]}) - only the latest is processed."
            )
        self._process_one(config, true_latest, layout)

    def _detect_dated_layout(self, config: SourceConfig, sample_partition: str) -> SourceLayout:
        """Detect the layout from one sample partition and check it against the config.

        Args:
            config: Source configuration.
            sample_partition: A discovered partition folder to inspect.

        Returns:
            The layout to use.
        """
        detected_layout = self._layout_detector.detect_dated_layout(
            config, sample_partition=sample_partition
        )
        return self._resolve_layout(config, detected_layout)

    def _run_flat(self, config: SourceConfig, run_date: str) -> None:
        """Process the current-state partition for a flat source.

        Always reprocesses on every run - there is no control-table
        skip-check like the dated path has, since a flat source has no
        separate partitions to tell apart as "already done".

        See Confluence: [PLACEHOLDER - orchestration design].

        Args:
            config: Source configuration.
            run_date: Used to derive this run's synthetic partition name.
        """
        partition_name = f"{config.source.partition_pattern}{run_date}"
        detected_layout = self._layout_detector.detect_flat_layout(config)
        layout = self._resolve_layout(config, detected_layout)
        self._process_one(config, partition_name, layout)

    def _resolve_layout(self, config: SourceConfig, detected_layout: SourceLayout) -> SourceLayout:
        """Compare detected layout against config.source.expected_layout.

        Args:
            config: Source configuration.
            detected_layout: What was actually detected this run.

        Returns:
            The layout to actually use.

        Raises:
            RuntimeError: If they differ and layout_drift_policy is FAIL.
        """
        if detected_layout is config.source.expected_layout:
            print(f"[{config.source_name}] Source layout: {detected_layout.value}")
            return config.source.expected_layout

        drift_message = (
            f"[{config.source_name}] Layout drift: config declares "
            f"{config.source.expected_layout.value!r}, detected {detected_layout.value!r}."
        )
        if config.source.layout_drift_policy is LayoutDriftPolicy.FAIL:
            raise RuntimeError(f"{drift_message} Failing per layout_drift_policy=FAIL.")

        self._logger.warning(f"{drift_message} Proceeding with detected layout.")
        return detected_layout

    def _process_one(self, config: SourceConfig, partition_name: str, layout: SourceLayout) -> None:
        """Ingest one partition, recording the result either way.

        Records SUCCESS or FAILED to the control table regardless of
        outcome, via the safe-write wrapper so an audit failure can't mask
        the real error. On failure, logs the exception then re-raises it
        wrapped as a RuntimeError.

        Args:
            config: Source configuration.
            partition_name: Partition to process.
            layout: Layout to read it with.

        Raises:
            RuntimeError: If ingestion fails.
        """
        started_at = datetime.now(timezone.utc)
        batch_id = f"{config.source_name}_{partition_name}_{int(started_at.timestamp())}"
        archive_path = ""  # stays empty if ingest_partition fails before archiving

        try:
            archive_path, row_count = self._ingestor.ingest_partition(
                config, partition_name, layout, batch_id
            )
            self._record_result_safely(
                config.source_name, partition_name, layout.value, archive_path,
                row_count, batch_id, "SUCCESS", started_at,
            )
            print(f"[{config.source_name}] Ingested {partition_name}: {row_count} rows.")
        except Exception as exc:
            self._logger.error(f"[{config.source_name}] Ingestion failed for {partition_name}: {exc}")
            self._record_result_safely(
                config.source_name, partition_name, layout.value, archive_path,
                0, batch_id, "FAILED", started_at, error_message=str(exc),
            )
            raise RuntimeError(f"Failed ingesting {config.source_name}/{partition_name}") from exc

    def _record_result_safely(self, *args, **kwargs) -> None:
        """Write a control table record without letting a failure here
        mask the real ingestion error the caller is already handling.

        Args:
            *args: Forwarded to LoadControlTable.record_result.
            **kwargs: Forwarded to LoadControlTable.record_result.
        """
        try:
            self._control.record_result(*args, **kwargs)
        except Exception as control_write_error:
            self._logger.error(
                f"Could not write control table record: {control_write_error}. "
                f"See the caller's exception for the actual ingestion failure."
            )
