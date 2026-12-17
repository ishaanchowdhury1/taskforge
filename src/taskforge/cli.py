"""Command line tool.

Usage:
    taskforge verify PATH
"""

import argparse

from taskforge.loader import TaskLoadError, find_task_folders, load_task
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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "verify":
        return run_verify(args.path, args.timeout)
    return 2
