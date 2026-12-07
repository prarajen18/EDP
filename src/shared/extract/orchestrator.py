"""Coordinate window-bounded dataset extraction and durable audit outcomes."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from urllib.parse import unquote

from constants import RunStatus
from runtime import RunParameters

from .extractor import DatasetExtractor
from .control_table import LoadControlTable
from .filesystem import SourceLayoutDetector
from .models import (
    FLAT_LAYOUTS,
    LayoutDriftPolicy,
    DatasetConfig,
    SourceLayout,
)


class ExtractOrchestrator:
    def __init__(
        self,
        layout_detector: SourceLayoutDetector,
        extractor: DatasetExtractor,
        control_table: LoadControlTable,
        logger: logging.Logger,
    ) -> None:
        """Store the collaborators this orchestrator coordinates.

        Args:
            layout_detector: Detects a source's physical layout.
            extractor: Reads the source and writes a target partition.
            control_table: Tracks (source, partition) success/failure.
            logger: Logger for extraction failures and layout diagnostics.
        """
        self._layout_detector = layout_detector
        self._extractor = extractor
        self._control = control_table
        self._logger = logger

    def run(self, config: DatasetConfig, parameters: RunParameters) -> None:
        """Select source partitions and record dataset and partition failures.

        Args:
            config: Source configuration.
            parameters: UTC half-open window and stable retry identifier.
        """
        started_at = datetime.now(timezone.utc)
        try:
            selected = self._select_partitions(config, parameters)
        except Exception as exc:
            self._record_result_safely(
                config.source_name,
                f"batch_id={parameters.batch_id}",
                config.source.expected_layout.value,
                0,
                parameters.batch_id,
                RunStatus.FAILED.value,
                started_at,
                error_message=str(exc),
            )
            raise

        if selected is not None:
            partitions, layout = selected
            for partition_name in partitions:
                self._process_one(config, partition_name, layout, parameters)

    def _select_partitions(
        self, config: DatasetConfig, parameters: RunParameters
    ) -> tuple[list[str], SourceLayout] | None:
        """Resolve the layout and partitions to extract before starting any reads."""
        expected_layout = config.source.expected_layout
        run_date = parameters.window_start.date().isoformat()
        synthetic_partition = f"{config.source.partition_pattern}{run_date}"

        if (
            config.source.watermark_column
            or expected_layout is SourceLayout.TABLE_DELTA
        ):
            return [synthetic_partition], expected_layout
        if expected_layout in FLAT_LAYOUTS:
            detected_layout = self._layout_detector.detect_flat_layout(config)
            return [synthetic_partition], self._resolve_layout(config, detected_layout)
        return self._select_dated_partitions(config, parameters)

    def _select_dated_partitions(
        self, config: DatasetConfig, parameters: RunParameters
    ) -> tuple[list[str], SourceLayout] | None:
        """Discover and select partition folders for a dated source.

        Full-snapshot sources process only the latest partition; older new
        ones are skipped. Incremental sources process every
        new partition, oldest first. A full load can reprocess completed
        partitions but cannot replace a newer completed snapshot.

        Args:
            config: Source configuration.
            parameters: Execution window and stable retry identifier.
        """
        if config.target.is_full_load:
            return self._select_dated_full_load(config, parameters)

        already_done = self._control.get_completed_partitions(config.source_name)
        new_partitions = self._extractor.discover_new_partitions(config, already_done)
        new_partitions = self._within_window(config, new_partitions, parameters)

        if not new_partitions:
            print(f"[{config.source_name}] No new partitions to process.")
            return None

        layout = self._detect_dated_layout(config, new_partitions[0])

        if config.source.is_full_snapshot:
            latest = self._latest_new_snapshot(config, already_done, new_partitions)
            return ([latest], layout) if latest is not None else None
        return new_partitions, layout

    def _select_dated_full_load(
        self, config: DatasetConfig, parameters: RunParameters
    ) -> tuple[list[str], SourceLayout] | None:
        """Select the latest eligible full load without regressing a snapshot.

        Args:
            config: Source configuration.
            parameters: Execution window and stable retry identifier.
        """
        available = self._extractor.discover_new_partitions(config, already_done=set())
        available = self._within_window(config, available, parameters)
        if not available:
            print(
                f"[{config.source_name}] No partitions found at source for full load."
            )
            return None

        latest = available[-1]  # discover_new_partitions returns oldest to newest
        if config.source.is_full_snapshot:
            completed = self._control.get_completed_partitions(config.source_name)
            newest = self._extractor.get_latest_partition(
                config, list(completed | {latest})
            )
            if newest != latest:
                self._logger.info(
                    "[%s] Skipping full load of %s; newer snapshot %s already completed.",
                    config.source_name,
                    latest,
                    newest,
                )
                return None

        layout = self._detect_dated_layout(config, latest)
        return [latest], layout

    @staticmethod
    def _within_window(
        config: DatasetConfig, partitions: list[str], parameters: RunParameters
    ) -> list[str]:
        """Select partition values inside the run's half-open time window.

        Args:
            config: Source partition pattern and optional datetime format.
            partitions: Discovered partition names to filter.
            parameters: UTC start-inclusive and end-exclusive run window.

        Returns:
            Partition names whose parsed timestamps fall within the window.
        """
        selected = []
        for partition in partitions:
            value = unquote(partition.removeprefix(config.source.partition_pattern))
            if config.source.partition_datetime_format:
                timestamp = datetime.strptime(
                    value, config.source.partition_datetime_format
                )
            else:
                timestamp = datetime.fromisoformat(value)
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            if parameters.window_start <= timestamp < parameters.window_end:
                selected.append(partition)
        return selected

    def _latest_new_snapshot(
        self,
        config: DatasetConfig,
        already_done: set[str],
        new_partitions: list[str],
    ) -> str | None:
        """Select only the latest snapshot if it has not been processed.

        Args:
            config: Source configuration.
            already_done: Partitions already recorded as successful.
            new_partitions: Newly discovered partitions, oldest to newest.
        """
        # Compare against already_done + new_partitions combined, not
        # just new_partitions - otherwise a prior is_full_load run
        # (which skips "already done") could make this regress the target
        # back to older data.
        true_latest = self._extractor.get_latest_partition(
            config, list(already_done | set(new_partitions))
        )
        if true_latest not in new_partitions:
            print(
                f"[{config.source_name}] {len(new_partitions)} newly discovered "
                f"partition(s) are all older than what's already processed "
                f"({true_latest}) - nothing to do."
            )
            return None

        skipped = [p for p in new_partitions if p != true_latest]
        if skipped:
            print(
                f"[{config.source_name}] Skipping {len(skipped)} superseded full-snapshot "
                f"partition(s) ({skipped[0]}..{skipped[-1]}) - only the latest is processed."
            )
        return true_latest

    def _detect_dated_layout(
        self, config: DatasetConfig, sample_partition: str
    ) -> SourceLayout:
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

    def _resolve_layout(
        self, config: DatasetConfig, detected_layout: SourceLayout
    ) -> SourceLayout:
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

    def _process_one(
        self,
        config: DatasetConfig,
        partition_name: str,
        layout: SourceLayout,
        parameters: RunParameters,
    ) -> None:
        """Extract one partition, recording the result either way.

        A SUCCESS audit write must succeed. While handling extraction failure,
        an additional FAILED-audit error is logged without masking the original.

        Args:
            config: Source configuration.
            partition_name: Partition to process.
            layout: Layout to read it with.
            parameters: Execution window and stable retry identifier.

        Raises:
            RuntimeError: If extraction fails.
        """
        started_at = datetime.now(timezone.utc)
        batch_id = parameters.batch_id

        try:
            row_count = self._extractor.extract_partition(
                config, partition_name, layout, parameters
            )
            self._control.record_result(
                config.source_name,
                partition_name,
                layout.value,
                row_count,
                batch_id,
                RunStatus.SUCCESS.value,
                started_at,
            )
            print(
                f"[{config.source_name}] Extracted {partition_name}: {row_count} rows."
            )
        except Exception as exc:
            self._logger.error(
                f"[{config.source_name}] Extraction failed for {partition_name}: {exc}"
            )
            self._record_result_safely(
                config.source_name,
                partition_name,
                layout.value,
                0,
                batch_id,
                RunStatus.FAILED.value,
                started_at,
                error_message=str(exc),
            )
            raise RuntimeError(
                f"Failed extracting {config.source_name}/{partition_name}"
            ) from exc

    def _record_result_safely(self, *args, **kwargs) -> None:
        """Write a control table record without letting a failure here
        mask the real extraction error the caller is already handling.

        Args:
            *args: Forwarded to LoadControlTable.record_result.
            **kwargs: Forwarded to LoadControlTable.record_result.
        """
        try:
            self._control.record_result(*args, **kwargs)
        except Exception as control_write_error:
            self._logger.error(
                f"Could not write control table record: {control_write_error}. "
                f"See the caller's exception for the actual extraction failure."
            )
