import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("runner", "arguments", "launcher", "version", "accepted"),
    [
        ("bash", ["python_setup.sh"], "python3.12", (3, 12, 15), False),
        ("bash", ["python_setup.sh"], "python3.12", (3, 12, 16), True),
        (
            "pwsh",
            ["-NoProfile", "-NonInteractive", "-File", "python_setup.ps1"],
            "py",
            (3, 12, 15),
            False,
        ),
        (
            "pwsh",
            ["-NoProfile", "-NonInteractive", "-File", "python_setup.ps1"],
            "py",
            (3, 12, 16),
            True,
        ),
    ],
)
def test_setup_checks_python_before_removing_venv(
    tmp_path, runner, arguments, launcher, version, accepted
):
    executable = shutil.which(runner)
    if executable is None or os.name == "nt":
        pytest.skip(f"{runner} with POSIX executable shims is not available")

    shim = tmp_path / launcher
    shim.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-3.12" ]; then shift; fi\n'
        'if [ "$1" = "-c" ]; then\n'
        f"  exec {shlex.quote(sys.executable)} -c "
        f"'import sys; sys.version_info = {version!r}; exec(sys.argv[1])' \"$2\"\n"
        "fi\n"
        + (
            "mkdir -p .venv/Scripts\n"
            """printf "throw 'venv creation reached'\\n" > .venv/Scripts/Activate.ps1\n"""
            "exit 0\n"
            if runner == "pwsh"
            else ""
        )
        + 'echo "venv creation reached" >&2\n'
        "exit 42\n"
    )
    shim.chmod(0o755)
    venv = tmp_path / ".venv"
    venv.mkdir()
    sentinel = venv / "keep"
    sentinel.write_text("existing environment")
    arguments[-1] = str(ROOT / arguments[-1])

    result = subprocess.run(
        [executable, *arguments],
        cwd=tmp_path,
        env={
            **os.environ,
            "PATH": f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}",
        },
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    if accepted:
        assert "venv creation reached" in result.stderr
        assert not sentinel.exists()
    else:
        assert "3.12.16" in result.stdout + result.stderr
        assert sentinel.read_text() == "existing environment"
