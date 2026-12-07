"""The sole Databricks wheel task entry point."""

import argparse
import logging
from collections.abc import Sequence
from dataclasses import fields

from shared.configuration import CONFIG_PIPELINES, load_configuration
from constants import (
    LOGGER_NAME,
    SPARK_TIMEZONE,
    SPARK_TIMEZONE_SETTING,
    Operation,
)
from runtime import DeploymentSettings, RunParameters


def main(argv: Sequence[str] | None = None, **named_parameters: str) -> None:
    """Validate task inputs and execute one pipeline in the Databricks workflow.

    Args:
        argv: CLI arguments; omit when passing named Databricks task parameters.
        **named_parameters: String-valued job inputs converted to CLI arguments.

    Returns:
        None. Pipeline outputs and audit records are written to configured tables.
    """
    if named_parameters:
        if argv is not None:
            raise ValueError("Use either CLI arguments or named task parameters.")
        if not all(isinstance(value, str) for value in named_parameters.values()):
            raise ValueError("Named task parameters must be strings.")
        argv = [
            argument
            for name, value in named_parameters.items()
            for argument in (f"--{name}", value)
        ]
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--pipeline",
        required=True,
        choices=tuple(sorted(set(CONFIG_PIPELINES.values()))),
    )
    parser.add_argument("--config_key", required=True)
    deployment_fields = tuple(field.name for field in fields(DeploymentSettings))
    run_fields = tuple(field.name for field in fields(RunParameters))
    for name in (*deployment_fields, *run_fields):
        parser.add_argument(f"--{name}", required=True)
    args = parser.parse_args(argv)
    values = vars(args)
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(LOGGER_NAME)
    settings = DeploymentSettings(**{name: values[name] for name in deployment_fields})
    parameters = RunParameters.from_strings(
        **{name: values[name] for name in run_fields}
    )
    configuration = load_configuration(args.pipeline, args.config_key, settings)
    logger.info(
        "Starting pipeline=%s config_key=%s environment=%s batch_id=%s",
        args.pipeline,
        args.config_key,
        settings.environment,
        parameters.batch_id,
    )
    if configuration.operation is Operation.NO_IO_EXAMPLE:
        logger.info(
            "pipeline=%s is a no-I/O example; no data has been transformed.",
            args.pipeline,
        )
        return

    from pyspark.sql import SparkSession

    spark = SparkSession.builder.getOrCreate()
    spark.conf.set(SPARK_TIMEZONE_SETTING, SPARK_TIMEZONE)
    if configuration.operation is Operation.TRANSFORM:
        from shared.transform.runner import TransformationRunner

        TransformationRunner(spark, logger).run(configuration, parameters)
        return

    from pyspark.dbutils import DBUtils

    from shared.extract.extractor import DatasetExtractor
    from shared.extract.control_table import LoadControlTable
    from shared.extract.orchestrator import ExtractOrchestrator
    from shared.extract.filesystem import (
        DatabricksFileSystemHelper,
        SourceLayoutDetector,
    )

    fs = DatabricksFileSystemHelper(DBUtils(spark).fs, logger)
    failures: list[Exception] = []
    for dataset in configuration.datasets:
        try:
            control = LoadControlTable(
                spark,
                dataset.control_table_name,
                dataset.control_table_path,
                configuration.pipeline,
                configuration.layer,
                logger,
            )
            orchestrator = ExtractOrchestrator(
                SourceLayoutDetector(fs),
                DatasetExtractor(spark, fs, logger),
                control,
                logger,
            )
            orchestrator.run(dataset, parameters)
        except Exception as error:
            error.add_note(
                f"pipeline={configuration.pipeline} dataset={dataset.source_name}"
            )
            logger.exception(
                "Dataset %s/%s failed", configuration.pipeline, dataset.source_name
            )
            failures.append(error)
    if failures:
        raise ExceptionGroup(
            f"Pipeline {configuration.pipeline}: {len(failures)} dataset(s) failed",
            failures,
        )


if __name__ == "__main__":
    main()
