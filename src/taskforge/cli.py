"""Command line tool.

Usage:
    taskforge verify PATH
    taskforge calibrate PATH --model MODEL

For calibrate, set TASKFORGE_API_KEY in the environment. The model and the
API address can also come from TASKFORGE_MODEL and TASKFORGE_BASE_URL.
"""

import argparse
import os

from taskforge.calibrate import CalibrationResult, calibrate
from taskforge.loader import TaskLoadError, find_task_folders, load_task
from taskforge.model import DEFAULT_BASE_URL, ModelError, OpenAICompatibleSolver
from taskforge.runner import DEFAULT_TIMEOUT, verify_golden


def run_verify(path: str, timeout: float) -> int:
    """Check every task at the path. Returns the exit code."""
    try:
        folders = find_task_folders(path)
    except TaskLoadError as error:
        print(f"error: {error}")
        return 2
    if not folders:
        print(f"error: no tasks found in {path}")
        return 2

    failed = 0
    for folder in folders:
        try:
            task = load_task(folder)
        except TaskLoadError as error:
            print(f"INVALID  {folder.name}")
            print(f"         {error}")
            failed += 1
            continue

        result = verify_golden(task, timeout=timeout)
        if result.passed:
            print(f"PASS     {task.id}  ({result.duration:.2f}s)")
        else:
            reason = "timed out" if result.timed_out else "tests failed"
            print(f"FAIL     {task.id}  ({reason})")
            failed += 1

    print(f"\n{len(folders)} task(s), {failed} failed")
    return 1 if failed else 0


def format_result(result: CalibrationResult) -> str:
    line = (
        f"{result.verdict:<9}  {result.task_id:<24} "
        f"{result.passes}/{result.attempts} = {result.solve_rate:.0%}  "
        f"(95% CI {result.ci_low:.0%}-{result.ci_high:.0%})"
    )
    if result.timeouts:
        line += f"  [{result.timeouts} timeout(s)]"
    return line


def run_calibrate(args: argparse.Namespace) -> int:
    """Measure the solve rate of a model on every task at the path."""
    model = args.model or os.environ.get("TASKFORGE_MODEL")
    if not model:
        print("error: no model given. Use --model or set TASKFORGE_MODEL")
        return 2
    base_url = args.base_url or os.environ.get("TASKFORGE_BASE_URL") or DEFAULT_BASE_URL
    api_key = os.environ.get("TASKFORGE_API_KEY")

    try:
        folders = find_task_folders(args.path)
    except TaskLoadError as error:
        print(f"error: {error}")
        return 2
    if not folders:
        print(f"error: no tasks found in {args.path}")
        return 2

    solver = OpenAICompatibleSolver(
        model=model,
        base_url=base_url,
        api_key=api_key,
        temperature=args.temperature,
    )
    print(f"model: {model}   attempts per task: {args.attempts}   temperature: {args.temperature}\n")

    counts = {"too_hard": 0, "in_range": 0, "too_easy": 0}
    problems = 0
    for folder in folders:
        try:
            task = load_task(folder)
        except TaskLoadError as error:
            print(f"INVALID    {folder.name}")
            print(f"           {error}")
            problems += 1
            continue

        try:
            result = calibrate(task, solver, attempts=args.attempts, timeout=args.timeout)
        except ModelError as error:
            print(f"error: the model API failed on {task.id}: {error}")
            return 2
        except ValueError as error:
            print(f"ERROR      {task.id}: {error}")
            problems += 1
            continue

        counts[result.verdict] += 1
        print(format_result(result))

    print(
        f"\nsummary: {counts['in_range']} in_range, "
        f"{counts['too_easy']} too_easy, {counts['too_hard']} too_hard"
    )
    return 1 if problems else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="taskforge",
        description="Create, verify and calibrate tasks for LLM agents.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    verify = subparsers.add_parser(
        "verify",
        help="check that each task's golden solution passes its own tests",
    )
    verify.add_argument("path", help="a task folder, or a folder that contains task folders")
    verify.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help="seconds allowed per task (default: 10)",
    )

    calibrate_parser = subparsers.add_parser(
        "calibrate",
        help="measure how often a model solves each task",
    )
    calibrate_parser.add_argument(
        "path", help="a task folder, or a folder that contains task folders"
    )
    calibrate_parser.add_argument(
        "--model", help="model name (or set TASKFORGE_MODEL)"
    )
    calibrate_parser.add_argument(
        "--base-url",
        help="API address that speaks the OpenAI chat format (or set TASKFORGE_BASE_URL)",
    )
    calibrate_parser.add_argument(
        "--attempts", type=int, default=10, help="tries per task (default: 10)"
    )
    calibrate_parser.add_argument(
        "--temperature", type=float, default=0.8, help="model temperature (default: 0.8)"
    )
    calibrate_parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help="seconds allowed per test run (default: 10)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "verify":
        return run_verify(args.path, args.timeout)
    if args.command == "calibrate":
        return run_calibrate(args)
    return 2
