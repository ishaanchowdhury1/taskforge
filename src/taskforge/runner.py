"""Run a task's tests against a solution.

The solution is written to solution.py and the task's tests to
test_solution.py inside a temporary folder. pytest then runs in a separate
process with a time limit.

Warning: this is NOT a secure sandbox yet. Only run tasks you trust, and run
model-written code on a throwaway machine. The only protection added so far:
environment variables that look like secrets are not passed to the solution.
"""

import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from taskforge.container import DEFAULT_ISOLATION, ISOLATION_MODES
from taskforge.schema import Task

DEFAULT_TIMEOUT = 10.0
MAX_OUTPUT_CHARS = 5000
SECRET_WORDS = ("KEY", "TOKEN", "SECRET", "PASSWORD")
PASSED_SUMMARY = re.compile(r"\b([1-9]\d*)\s+passed\b")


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


def _clean_environment() -> dict[str, str]:
    """Copy the environment but leave out anything that looks like a secret.

    Solutions (including ones written by a model) must not be able to read
    API keys. Names starting with TASKFORGE_ or containing KEY, TOKEN, SECRET
    or PASSWORD are removed.
    """
    env = {}
    for name, value in os.environ.items():
        upper = name.upper()
        if upper.startswith("TASKFORGE_") or any(word in upper for word in SECRET_WORDS):
            continue
        env[name] = value
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    return env


def _pytest_reported_pass(stdout: str, junit_path: Path) -> bool:
    """Confirm pytest finished normally and reported at least one passing test."""
    if not PASSED_SUMMARY.search(stdout) or not junit_path.is_file():
        return False
    try:
        root = ET.parse(junit_path).getroot()
    except ET.ParseError:
        return False
    suites = [root] if root.tag == "testsuite" else root.findall(".//testsuite")
    if not suites:
        return False
    passed_tests = 0
    for suite in suites:
        total = int(suite.attrib.get("tests", 0))
        failures = int(suite.attrib.get("failures", 0))
        errors = int(suite.attrib.get("errors", 0))
        skipped = int(suite.attrib.get("skipped", 0))
        if failures or errors:
            return False
        passed_tests += total - failures - errors - skipped
    return passed_tests >= 1


def run_task(
    task: Task,
    solution: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    extra_files: Mapping[str, str] | None = None,
    extra_pytest_args: Sequence[str] | None = None,
    isolation: str = DEFAULT_ISOLATION,
) -> RunResult:
    """Run the task's tests against a solution.

    If solution is None, the task's golden solution is used.
    isolation may be "process" (default) or "container" (optional Docker mode).
    """
    if isolation not in ISOLATION_MODES:
        raise ValueError(f"unknown isolation mode '{isolation}'; expected one of {ISOLATION_MODES}")
    if isolation == "container":
        from taskforge.container import run_task_in_container

        return run_task_in_container(
            task,
            solution=solution,
            timeout=timeout,
            extra_files=extra_files,
            extra_pytest_args=extra_pytest_args,
        )

    code = task.golden_solution if solution is None else solution

    env = _clean_environment()

    with tempfile.TemporaryDirectory(prefix="taskforge-") as rootdir:
        root = Path(rootdir)
        folder = root / "work"
        folder.mkdir()
        junit_path = root / "junit.xml"
        (folder / "solution.py").write_text(code, encoding="utf-8")
        (folder / "test_solution.py").write_text(task.tests, encoding="utf-8")
        if extra_files:
            for filename, content in extra_files.items():
                (folder / filename).write_text(content, encoding="utf-8")

        command = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            f"--junitxml={junit_path}",
            *(extra_pytest_args or ()),
            "test_solution.py",
        ]

        start = time.monotonic()
        try:
            completed = subprocess.run(
                command,
                cwd=folder,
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

        stdout = _to_text(completed.stdout)
        passed = completed.returncode == 0 and _pytest_reported_pass(stdout, junit_path)
        return RunResult(
            passed=passed,
            timed_out=False,
            returncode=completed.returncode,
            stdout=stdout,
            stderr=_to_text(completed.stderr),
            duration=time.monotonic() - start,
        )


def verify_golden(
    task: Task,
    timeout: float = DEFAULT_TIMEOUT,
    isolation: str = DEFAULT_ISOLATION,
) -> RunResult:
    """Check that the task's own golden solution passes its own tests."""
    return run_task(task, solution=None, timeout=timeout, isolation=isolation)
