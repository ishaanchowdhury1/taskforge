"""Run a task's tests against a solution.

The solution is written to solution.py and the task's tests to
test_solution.py inside a temporary folder. pytest then runs in a separate
process with a time limit.

Warning: this is NOT a secure sandbox yet. Only run tasks you trust.
"""

import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from taskforge.schema import Task

DEFAULT_TIMEOUT = 10.0
MAX_OUTPUT_CHARS = 5000


@dataclass(frozen=True)
class RunResult:
    passed: bool
    timed_out: bool
    returncode: int | None
    stdout: str
    stderr: str
    duration: float


def _to_text(data: str | bytes | None) -> str:
    """Turn process output into a short string."""
    if data is None:
        return ""
    if isinstance(data, bytes):
        data = data.decode("utf-8", errors="replace")
    return data[-MAX_OUTPUT_CHARS:]


def run_task(
    task: Task,
    solution: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> RunResult:
    """Run the task's tests against a solution.

    If solution is None, the task's golden solution is used.
    """
    code = task.golden_solution if solution is None else solution

    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    with tempfile.TemporaryDirectory(prefix="taskforge-") as workdir:
        folder = Path(workdir)
        (folder / "solution.py").write_text(code, encoding="utf-8")
        (folder / "test_solution.py").write_text(task.tests, encoding="utf-8")

        command = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "test_solution.py",
        ]

        start = time.monotonic()
        try:
            completed = subprocess.run(
                command,
                cwd=workdir,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
                stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired as error:
            return RunResult(
                passed=False,
                timed_out=True,
                returncode=None,
                stdout=_to_text(error.stdout),
                stderr=_to_text(error.stderr),
                duration=time.monotonic() - start,
            )

        return RunResult(
            passed=completed.returncode == 0,
            timed_out=False,
            returncode=completed.returncode,
            stdout=_to_text(completed.stdout),
            stderr=_to_text(completed.stderr),
            duration=time.monotonic() - start,
        )


def verify_golden(task: Task, timeout: float = DEFAULT_TIMEOUT) -> RunResult:
    """Check that the task's own golden solution passes its own tests."""
    return run_task(task, solution=None, timeout=timeout)
