"""Measure how often a solver passes a task.

A solver is any function that takes a Task and returns solution code as text.
calibrate() runs the solver several times, runs the task's tests on each
answer, and reports the solve rate, a confidence interval and a verdict.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

from taskforge.runner import DEFAULT_TIMEOUT, run_task, verify_golden
from taskforge.schema import Task

Solver = Callable[[Task], str]

DEFAULT_LOW = 0.10
DEFAULT_HIGH = 0.30


@dataclass(frozen=True)
class CalibrationResult:
    task_id: str
    attempts: int
    passes: int
    timeouts: int
    solve_rate: float
    ci_low: float
    ci_high: float
    verdict: str  # "too_hard", "in_range" or "too_easy"


def wilson_interval(passes: int, attempts: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson confidence interval for a solve rate.

    It stays sensible with few attempts, even when passes is 0 or equal to attempts.
    """
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    if not 0 <= passes <= attempts:
        raise ValueError("passes must be between 0 and attempts")

    p = passes / attempts
    denominator = 1 + z * z / attempts
    centre = (p + z * z / (2 * attempts)) / denominator
    half = (
        z
        * math.sqrt(p * (1 - p) / attempts + z * z / (4 * attempts * attempts))
        / denominator
    )
    return max(0.0, centre - half), min(1.0, centre + half)


def classify(solve_rate: float, low: float = DEFAULT_LOW, high: float = DEFAULT_HIGH) -> str:
    """Say whether a solve rate is too hard, in range or too easy."""
    if solve_rate < low:
        return "too_hard"
    if solve_rate > high:
        return "too_easy"
    return "in_range"


def calibrate(
    task: Task,
    solver: Solver,
    attempts: int = 10,
    timeout: float = DEFAULT_TIMEOUT,
    low: float = DEFAULT_LOW,
    high: float = DEFAULT_HIGH,
) -> CalibrationResult:
    """Run the solver on the task several times and measure its solve rate.

    The task's own golden solution must pass first. If it does not, the task
    is broken and measuring a solver on it would be meaningless.
    """
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    if not 0.0 <= low <= high <= 1.0:
        raise ValueError("low and high must satisfy 0 <= low <= high <= 1")

    golden = verify_golden(task, timeout=timeout)
    if not golden.passed:
        details = (golden.stderr or golden.stdout).strip()[-500:]
        message = f"golden solution of task '{task.id}' does not pass its own tests"
        if golden.timed_out:
            message += " (timed out)"
        if details:
            message += f"\n{details}"
        raise ValueError(message)

    passes = 0
    timeouts = 0
    for _ in range(attempts):
        result = run_task(task, solution=solver(task), timeout=timeout)
        if result.passed:
            passes += 1
        if result.timed_out:
            timeouts += 1

    solve_rate = passes / attempts
    ci_low, ci_high = wilson_interval(passes, attempts)

    return CalibrationResult(
        task_id=task.id,
        attempts=attempts,
        passes=passes,
        timeouts=timeouts,
        solve_rate=solve_rate,
        ci_low=ci_low,
        ci_high=ci_high,
        verdict=classify(solve_rate, low, high),
    )
