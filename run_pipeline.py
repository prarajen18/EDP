"""Execute one configured pipeline from a Databricks Git checkout."""

import sys
from pathlib import Path

CONFIG_KEY = "bronze-example-order-v2"
ENVIRONMENT = "dev"
WINDOW_START = "2026-11-25T00:00:00Z"
WINDOW_END = "2026-11-26T00:00:00Z"
BATCH_ID = "manual_example_order"


def run_pipeline() -> None:
    """Run the selected config with its normal destinations and audit writes."""
    roots = []
    script_path = globals().get("__file__")
    if script_path:
        roots.append(Path(script_path).resolve().parent)
    roots.append(Path.cwd().resolve())

    source_directory = None
    for root in roots:
        for candidate in (root, *root.parents):
            source = candidate / "src"
            if source.is_dir() and (source / "main.py").is_file():
                source_directory = source
                break
        if source_directory is not None:
            break
    if source_directory is None:
        raise FileNotFoundError(
            "Source checkout not found. Run this file from a repository checkout."
        )
    source_path = str(source_directory)
    if source_path not in sys.path:
        sys.path.insert(0, source_path)

    from main import main
    from shared.configuration import CONFIG_PIPELINES

    if CONFIG_KEY not in CONFIG_PIPELINES:
        raise ValueError(
            f"Unknown config key: {CONFIG_KEY}. "
            f"Choose from: {', '.join(CONFIG_PIPELINES)}"
        )
    main(
        pipeline=CONFIG_PIPELINES[CONFIG_KEY],
        config_key=CONFIG_KEY,
        environment=ENVIRONMENT,
        window_start=WINDOW_START,
        window_end=WINDOW_END,
        batch_id=BATCH_ID,
    )


if __name__ == "__main__":
    run_pipeline()
