"""Build the deployment wheel without downloading or packaging dependencies."""

import argparse
import configparser
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from email.parser import Parser
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
PROJECT_FILE = ROOT / "pyproject.toml"
PROJECT_CONFIG = tomllib.loads(PROJECT_FILE.read_text(encoding="utf-8"))
PROJECT = PROJECT_CONFIG["project"]
WHEEL_DISTRIBUTION = re.sub(r"[-_.]+", "_", PROJECT["name"])
WHEEL_PATTERN = f"{WHEEL_DISTRIBUTION}-*.whl"
DIST_DIRECTORY = ROOT / "dist"
SOURCE_DIRECTORY = ROOT / "src"


def validate_wheel(wheel: Path) -> None:
    """Check package identity, Python compatibility, entry point and syntax."""
    expected_name = f"{WHEEL_DISTRIBUTION}-{PROJECT['version']}-py3-none-any.whl"
    metadata_directory = f"{WHEEL_DISTRIBUTION}-{PROJECT['version']}.dist-info"
    if wheel.name != expected_name:
        raise RuntimeError("Wheel does not match the repository version.")
    with ZipFile(wheel) as wheel_contents:
        names = wheel_contents.namelist()
        for name in names:
            if name.endswith(".py"):
                compile(wheel_contents.read(name), name, "exec")
        for package, patterns in PROJECT_CONFIG["tool"]["setuptools"][
            "package-data"
        ].items():
            package_directory = SOURCE_DIRECTORY.joinpath(*package.split("."))
            for pattern in patterns:
                resources = list(package_directory.glob(pattern))
                if not resources:
                    raise RuntimeError(f"No package data matches {package}/{pattern}.")
                for resource in resources:
                    expected_resource = resource.relative_to(
                        SOURCE_DIRECTORY
                    ).as_posix()
                    if expected_resource not in names:
                        raise RuntimeError(
                            f"Packaged resource is missing: {expected_resource}"
                        )
        metadata = Parser().parsestr(
            wheel_contents.read(f"{metadata_directory}/METADATA").decode()
        )
        if metadata["Name"] != PROJECT["name"]:
            raise RuntimeError("Wheel distribution name is incorrect.")
        if metadata["Version"] != PROJECT["version"]:
            raise RuntimeError("Wheel version does not match project metadata.")
        if set(metadata["Requires-Python"].split(",")) != set(
            PROJECT["requires-python"].split(",")
        ):
            raise RuntimeError("Wheel Python compatibility is incorrect.")
        if metadata.get_all("Requires-Dist"):
            raise RuntimeError(
                "The deployment wheel must not install runtime dependencies."
            )
        entry_points = configparser.ConfigParser()
        entry_points.read_string(
            wheel_contents.read(f"{metadata_directory}/entry_points.txt").decode()
        )
        if dict(entry_points["console_scripts"]) != PROJECT["scripts"]:
            raise RuntimeError("Wheel entry points do not match project metadata.")


def main() -> None:
    """Build one wheel, replacing only this product's previous wheel artifacts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--use-existing",
        action="store_true",
        help="Validate and deploy the wheel downloaded from the CI validation stage.",
    )
    args = parser.parse_args()
    if args.use_existing:
        wheels = list(DIST_DIRECTORY.glob(WHEEL_PATTERN))
        if len(wheels) != 1:
            raise RuntimeError("Expected exactly one prebuilt deployment wheel.")
        validate_wheel(wheels[0])
        print(f"Using validated wheel {wheels[0]}")
        return
    with tempfile.TemporaryDirectory(prefix=f"{PROJECT['name']}-wheel-") as staging:
        project = Path(staging) / "project"
        project.mkdir()
        for name in ("pyproject.toml", "README.md"):
            shutil.copy2(ROOT / name, project / name)
        shutil.copytree(
            SOURCE_DIRECTORY,
            project / "src",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info"),
        )
        subprocess.run(
            [
                sys.executable,
                "-m",
                "build",
                "--wheel",
                "--no-isolation",
                "--outdir",
                staging,
                str(project),
            ],
            check=True,
        )
        wheels = list(Path(staging).glob(WHEEL_PATTERN))
        if len(wheels) != 1:
            raise RuntimeError("Expected exactly one example-data-product wheel.")
        wheel = wheels[0]
        validate_wheel(wheel)
        DIST_DIRECTORY.mkdir(exist_ok=True)
        for previous in DIST_DIRECTORY.glob(WHEEL_PATTERN):
            previous.unlink()
        output = DIST_DIRECTORY / wheel.name
        output.write_bytes(wheel.read_bytes())
        print(f"Built {output}")


if __name__ == "__main__":
    main()
