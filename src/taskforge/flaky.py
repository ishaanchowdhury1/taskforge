"""Flaky-test detection for tasks.

Runs a task's golden solution multiple times under fixed test ordering
(-p no:randomly) and also in reversed collection order to surface
non-determinism, timing sensitivity, or hidden state shared between tests.
"""

from dataclasses import dataclass, field

from taskforge.calibrate import parse_failed_tests
from taskforge.container import DEFAULT_ISOLATION
from taskforge.runner import DEFAULT_TIMEOUT, RunResult, run_task
from taskforge.schema import Task

REVERSE_ORDER_CONFTEST = (
    "def pytest_collection_modifyitems(items):\n"
    "    items.reverse()\n"
)


@dataclass(frozen=True)
class FlakyResult:
    """Summary of repeated and reordered test runs for one task."""

    task_id: str
    runs: int
    passes: int
    failures: int
    timeouts: int
    flaky: bool
    order_dependent: bool
    all_passed: bool
    min_duration: float
    max_duration: float
    reasons: list[str] = field(default_factory=list)


def _signature(result: RunResult) -> tuple[bool, bool, int | None, tuple[str, ...]]:
    return (
        result.passed,
        result.timed_out,
        result.returncode,
        tuple(sorted(parse_failed_tests(result.stdout))),
    )


def check_flaky(
    task: Task,
    runs: int = 5,
    timeout: float = DEFAULT_TIMEOUT,
    isolation: str = DEFAULT_ISOLATION,
) -> FlakyResult:
    """Run a task's golden solution tests repeatedly and in reverse order."""
    if runs < 2:
        raise ValueError("runs must be at least 2")

    forward_results: list[RunResult] = []
    for _ in range(runs):
        forward_results.append(
            run_task(
                task,
                solution=None,
                timeout=timeout,
                extra_pytest_args=["-p", "no:randomly"],
                isolation=isolation,
            )
        )

    reversed_result = run_task(
        task,
        solution=None,
        timeout=timeout,
        extra_files={"conftest.py": REVERSE_ORDER_CONFTEST},
        extra_pytest_args=["-p", "no:randomly"],
        isolation=isolation,
    )

    forward_sigs = {_signature(r) for r in forward_results}
    reversed_sig = _signature(reversed_result)

    reasons: list[str] = []
    inconsistent_forward = len(forward_sigs) > 1
    if inconsistent_forward:
        reasons.append("results differed across repeated runs")

    order_dependent = reversed_sig not in forward_sigs
    if order_dependent:
        reasons.append("reversed test order gave a different result")

    all_runs = [*forward_results, reversed_result]
    passes = sum(1 for r in forward_results if r.passed)
    failures = runs - passes
    timeouts = sum(1 for r in all_runs if r.timed_out)
    all_passed = all(r.passed for r in all_runs)
    if not all_passed and not inconsistent_forward and not order_dependent:
        reasons.append("golden solution failed every run")

    flaky = inconsistent_forward or order_dependent
    durations = [r.duration for r in all_runs]
    return FlakyResult(
        task_id=task.id,
        runs=runs,
        passes=passes,
        failures=failures,
        timeouts=timeouts,
        flaky=flaky,
        order_dependent=order_dependent,
        all_passed=all_passed,
        min_duration=min(durations),
        max_duration=max(durations),
        reasons=reasons,
    )
