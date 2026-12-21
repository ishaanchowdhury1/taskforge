"""Measure how often a solver passes a task.

A solver is any function that takes a Task and returns solution code as text.
calibrate() runs the solver several times, runs the task's tests on each
answer, and reports the solve rate, a confidence interval, a verdict, whether
the verdict can be trusted, and which tests failed most often.
"""

import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from taskforge.container import DEFAULT_ISOLATION
from taskforge.runner import DEFAULT_TIMEOUT, RunResult, run_task, verify_golden
from taskforge.schema import Task

Solver = Callable[[Task], str]
AttemptHook = Callable[[int, str, RunResult], None]

DEFAULT_LOW = 0.10
DEFAULT_HIGH = 0.30

LOAD_ERROR = "(error while loading the solution)"
FAILED_LINE = re.compile(
    r"^(?:FAILED|ERROR) test_solution\.py(?:::(.+?))?(?: - .*)?$",
    re.MULTILINE,
)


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
    failed_tests: dict[str, int] = field(default_factory=dict)  # test name -> attempts it failed in
    confident: bool = True  # False when the 95% interval is too wide to trust the verdict

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary representation."""
        return asdict(self)


def calibration_report_to_dict(
    results: Sequence[CalibrationResult],
    *,
    model: str | None = None,
    attempts: int | None = None,
    max_attempts: int | None = None,
    temperature: float | None = None,
    low: float = DEFAULT_LOW,
    high: float = DEFAULT_HIGH,
) -> dict[str, Any]:
    """Build a JSON-serializable calibration report dictionary."""
    return {
        "model": model,
        "attempts": attempts,
        "max_attempts": max_attempts,
        "temperature": temperature,
        "target_band": [low, high],
        "results": [result.to_dict() for result in results],
    }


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


def is_confident(
    ci_low: float,
    ci_high: float,
    low: float = DEFAULT_LOW,
    high: float = DEFAULT_HIGH,
) -> bool:
    """Say whether the whole 95% interval agrees with the verdict.

    True when the interval is entirely below the target band, entirely above
    it, or entirely inside it. False when it crosses an edge of the band,
    which means more attempts are needed before trusting the label.
    """
    if ci_high < low or ci_low > high:
        return True
    return ci_low >= low and ci_high <= high


def parse_failed_tests(output: str) -> list[str]:
    """Read the names of the failed tests from pytest output.

    A problem that stops the tests from loading at all (for example a syntax
    error in the solution) is reported as one item named LOAD_ERROR.
    """
    return [name or LOAD_ERROR for name in FAILED_LINE.findall(output)]


def calibrate(
    task: Task,
    solver: Solver,
    attempts: int = 10,
    timeout: float = DEFAULT_TIMEOUT,
    low: float = DEFAULT_LOW,
    high: float = DEFAULT_HIGH,
    on_attempt: AttemptHook | None = None,
    max_attempts: int | None = None,
    isolation: str = DEFAULT_ISOLATION,
) -> CalibrationResult:
    """Run the solver on the task several times and measure its solve rate.

    attempts is the minimum number of tries. If max_attempts is larger, the
    solver keeps going after that, one try at a time, until the verdict is
    confident (see is_confident) or max_attempts is reached. Tasks that are
    clearly easy or clearly hard therefore stop early and save requests.

    The task's own golden solution must pass first. If it does not, the task
    is broken and measuring a solver on it would be meaningless.

    on_attempt, if given, is called after every attempt with the attempt
    number (starting at 1), the code the solver wrote and the RunResult.
    """
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    if not 0.0 <= low <= high <= 1.0:
        raise ValueError("low and high must satisfy 0 <= low <= high <= 1")
    if max_attempts is None:
        max_attempts = attempts
    if max_attempts < attempts:
        raise ValueError("max_attempts must be at least attempts")

    golden = verify_golden(task, timeout=timeout, isolation=isolation)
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
    failure_counts = Counter()
    done = 0
    for index in range(1, max_attempts + 1):
        code = solver(task)
        result = run_task(task, solution=code, timeout=timeout, isolation=isolation)
        if result.passed:
            passes += 1
        else:
            failure_counts.update(set(parse_failed_tests(result.stdout)))
        if result.timed_out:
            timeouts += 1
        if on_attempt is not None:
            on_attempt(index, code, result)
        done = index
        if done >= attempts and is_confident(*wilson_interval(passes, done), low, high):
            break

    solve_rate = passes / done
    ci_low, ci_high = wilson_interval(passes, done)

    return CalibrationResult(
        task_id=task.id,
        attempts=done,
        passes=passes,
        timeouts=timeouts,
        solve_rate=solve_rate,
        ci_low=ci_low,
        ci_high=ci_high,
        verdict=classify(solve_rate, low, high),
        failed_tests=dict(failure_counts.most_common()),
        confident=is_confident(ci_low, ci_high, low, high),
    )
