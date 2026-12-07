from unittest.mock import ANY, Mock

import pytest

from shared.extract.filesystem import SourceListingError
from shared.extract.models import (
    DatasetConfig,
    SourceLayout,
    SourceLocation,
    TargetLocation,
)
from runtime import RunParameters


def config(snapshot=False, layout=SourceLayout.DATED_PLAIN_FILES):
    return DatasetConfig(
        "source",
        SourceLocation("source", expected_layout=layout, is_full_snapshot=snapshot),
        TargetLocation("bronze"),
    )


@pytest.fixture
def parameters():
    return RunParameters.from_strings(
        "2026-11-25T00:00:00Z", "2026-11-27T00:00:00Z", "stable_batch"
    )


def orchestrator(module, partitions=(), completed=()):
    detector = Mock()
    detector.detect_dated_layout.return_value = SourceLayout.DATED_PLAIN_FILES
    detector.detect_flat_layout.return_value = SourceLayout.FLAT_FILES
    extractor = Mock()
    extractor.discover_new_partitions.return_value = list(partitions)
    extractor.get_latest_partition.side_effect = lambda _, values: max(values)
    extractor.extract_partition.return_value = 12
    control = Mock()
    control.get_completed_partitions.return_value = set(completed)
    result = module.ExtractOrchestrator(detector, extractor, control, Mock())
    return result, extractor, control


def test_dated_incremental_respects_half_open_window_and_batch_id(
    extract_modules, parameters
):
    _, module = extract_modules
    runner, extractor, control = orchestrator(
        module,
        [
            "load_dt=2026-11-24",
            "load_dt=2026-11-25",
            "load_dt=2026-11-26",
            "load_dt=2026-11-27",
        ],
    )
    runner.run(config(), parameters)
    assert [call.args[1] for call in extractor.extract_partition.call_args_list] == [
        "load_dt=2026-11-25",
        "load_dt=2026-11-26",
    ]
    assert all(
        call.args[3] == parameters
        for call in extractor.extract_partition.call_args_list
    )
    assert control.record_result.call_count == 2
    assert control.record_result.call_args.args[3:6] == (12, "stable_batch", "SUCCESS")


def test_snapshot_does_not_regress_to_previously_superseded_partition(
    extract_modules, parameters
):
    _, module = extract_modules
    runner, extractor, _ = orchestrator(
        module, ["load_dt=2026-11-25"], ["load_dt=2026-11-26"]
    )
    runner.run(config(snapshot=True), parameters)
    extractor.extract_partition.assert_not_called()


@pytest.mark.parametrize(
    ("completed_partition", "expected_writes"),
    [("load_dt=2026-11-27", 0), ("load_dt=2026-11-25", 1)],
    ids=["skip-older-snapshot", "allow-reloading-current-snapshot"],
)
def test_full_load_preserves_dated_snapshot_freshness(
    extract_modules, parameters, completed_partition, expected_writes
):
    _, module = extract_modules
    candidate = "load_dt=2026-11-25"
    runner, extractor, _ = orchestrator(
        module, [candidate, "load_dt=2026-11-27"], [completed_partition]
    )
    dataset = config(snapshot=True)
    dataset.target.is_full_load = True

    runner.run(dataset, parameters)

    assert [call.args[1] for call in extractor.extract_partition.call_args_list] == [
        candidate
    ] * expected_writes


def test_flat_sources_use_window_start_as_synthetic_partition(
    extract_modules, parameters
):
    _, module = extract_modules
    runner, extractor, _ = orchestrator(module)
    runner.run(config(layout=SourceLayout.FLAT_FILES), parameters)
    assert extractor.extract_partition.call_args.args[1] == "load_dt=2026-11-25"


def test_unity_catalog_datasets_do_not_use_filesystem_discovery(
    extract_modules, parameters
):
    _, module = extract_modules
    runner, extractor, control = orchestrator(module)
    runner.run(config(layout=SourceLayout.TABLE_DELTA), parameters)
    extractor.extract_partition.assert_called_once()
    runner._layout_detector.detect_flat_layout.assert_not_called()
    extractor.discover_new_partitions.assert_not_called()
    assert control.record_result.call_args.args[2] == "table_delta"


def test_success_audit_failure_fails_the_run(extract_modules, parameters):
    _, module = extract_modules
    runner, _, control = orchestrator(module, ["load_dt=2026-11-25"])
    control.record_result.side_effect = OSError("audit unavailable")
    with pytest.raises(RuntimeError, match="Failed extracting"):
        runner.run(config(), parameters)


def test_extract_failure_is_not_masked_by_failed_audit(extract_modules, parameters):
    _, module = extract_modules
    runner, extractor, control = orchestrator(module, ["load_dt=2026-11-25"])
    extractor.extract_partition.side_effect = ValueError("schema drift")
    control.record_result.side_effect = OSError("audit unavailable")
    with pytest.raises(RuntimeError) as failure:
        runner.run(config(), parameters)
    assert str(failure.value.__cause__) == "schema drift"
    control.record_result.assert_called_once()


@pytest.mark.parametrize("audit_unavailable", [False, True])
def test_discovery_failure_attempts_a_dataset_audit_and_preserves_the_original_error(
    extract_modules, parameters, audit_unavailable
):
    _, module = extract_modules
    runner, extractor, control = orchestrator(module)
    discovery_error = SourceListingError("Cannot list storage path")
    extractor.discover_new_partitions.side_effect = discovery_error
    if audit_unavailable:
        control.record_result.side_effect = OSError("audit unavailable")

    with pytest.raises(SourceListingError) as failure:
        runner.run(config(), parameters)

    assert failure.value is discovery_error
    extractor.extract_partition.assert_not_called()
    control.record_result.assert_called_once_with(
        "source",
        "batch_id=stable_batch",
        "dated_plain_files",
        0,
        "stable_batch",
        "FAILED",
        ANY,
        error_message="Cannot list storage path",
    )


def test_layout_drift_fails_before_writing(extract_modules, parameters):
    _, module = extract_modules
    runner, extractor, _ = orchestrator(module, ["load_dt=2026-11-25"])
    runner._layout_detector.detect_dated_layout.return_value = (
        SourceLayout.PER_PARTITION_DELTA
    )
    with pytest.raises(RuntimeError, match="Layout drift"):
        runner.run(config(), parameters)
    extractor.extract_partition.assert_not_called()


def test_timezone_partition_window_is_compared_as_instants(extract_modules, parameters):
    _, module = extract_modules
    source = config()
    source.source.partition_datetime_format = "%Y-%m-%dT%H:%M:%S%z"
    partitions = [
        "load_dt=2026-11-25T01%3A00%3A00+02%3A00",
        "load_dt=2026-11-25T02%3A00%3A00+02%3A00",
    ]
    assert module.ExtractOrchestrator._within_window(
        source, partitions, parameters
    ) == [partitions[1]]
