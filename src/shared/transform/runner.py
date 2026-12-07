"""Execute a registered multi-input transformation with blocking load gates."""

from __future__ import annotations

import logging
from contextlib import ExitStack
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from pyspark.sql import SparkSession

from constants import Operation, RunStatus
from runtime import RunParameters
from shared.extract.control_table import LoadControlTable
from shared.load import DeltaTableLoader

if TYPE_CHECKING:
    from shared.configuration import PipelineConfiguration


class TransformationRunner:
    """Materialize and validate all outputs before sequential full-refresh writes."""

    def __init__(self, spark: SparkSession, logger: logging.Logger) -> None:
        """Prepare the runner and shared Delta writer.

        Args:
            spark: Active Spark session for input reads and output writes.
            logger: Logger for progress, quality failures, and audit errors.
        """
        self._spark = spark
        self._logger = logger
        self._loader = DeltaTableLoader(spark, logger)

    def run(self, config: PipelineConfiguration, parameters: RunParameters) -> None:
        """Run the configured transformation against current input tables.

        Args:
            config: Resolved pipeline and transformation contract.
            parameters: Run window and stable batch identifier for audit records.

        Returns:
            None. Validated output tables and execution audit rows are written.

        Raises:
            ValueError: If the pipeline lacks a valid transform contract.
            Exception: If validation, target preflight, or a write fails.
        """
        contract = config.transformation
        if config.operation is not Operation.TRANSFORM or contract is None:
            raise ValueError(
                "Transformation execution requires a transformation contract."
            )
        handler = contract.handler
        control = LoadControlTable(
            self._spark,
            contract.control_table,
            contract.control_table_path,
            config.pipeline,
            config.layer,
            self._logger,
        )
        started_at = datetime.now(timezone.utc)
        partition = f"batch_id={parameters.batch_id}"
        self._logger.info(
            "Full-refresh pipeline=%s batch_id=%s reads current input tables; "
            "the execution window is not a data filter.",
            config.pipeline,
            parameters.batch_id,
        )
        try:
            with ExitStack() as resources:
                inputs = {}
                for name, table in contract.inputs.items():
                    frame = self._spark.table(table).persist()
                    resources.callback(frame.unpersist)
                    frame.count()
                    inputs[name] = frame
                handler.validate_inputs(inputs)
                transformed = (
                    handler.generate(self._spark)
                    if handler.generate is not None
                    else handler.transform(inputs)
                )
                if set(transformed) != set(contract.outputs):
                    raise ValueError(
                        "Handler results must match the configured output names."
                    )
                outputs = {}
                counts = {}
                for name, frame in transformed.items():
                    outputs[name] = frame.persist()
                    resources.callback(outputs[name].unpersist)
                    counts[name] = outputs[name].count()
                handler.validate_outputs(outputs)
                for name, output in contract.outputs.items():
                    self._loader.validate_target(output.table_name, output.target)
                    if output.target.validate_schema_drift:
                        self._loader.validate_schema(output.table_name, outputs[name])
                for name, output in contract.outputs.items():
                    self._loader.overwrite(
                        output.table_name, output.target, outputs[name]
                    )
                    control.record_result(
                        name,
                        partition,
                        "transformation",
                        counts[name],
                        parameters.batch_id,
                        RunStatus.SUCCESS.value,
                        started_at,
                    )
                    self._logger.info(
                        "Loaded pipeline=%s output=%s rows=%s batch_id=%s",
                        config.pipeline,
                        name,
                        counts[name],
                        parameters.batch_id,
                    )
        except Exception as error:
            self._logger.exception(
                "Transformation pipeline=%s failed.", config.pipeline
            )
            try:
                control.record_result(
                    "pipeline",
                    partition,
                    "transformation",
                    0,
                    parameters.batch_id,
                    RunStatus.FAILED.value,
                    started_at,
                    error_message=str(error),
                )
            except Exception:
                self._logger.exception(
                    "Could not record failure for pipeline=%s.", config.pipeline
                )
            raise
