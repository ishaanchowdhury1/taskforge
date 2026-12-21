"""Command line tool.

Usage:
    taskforge verify PATH
    taskforge calibrate PATH --model MODEL [--save-attempts DIR]

For calibrate, set TASKFORGE_API_KEY in the environment. The model and the
API address can also come from TASKFORGE_MODEL and TASKFORGE_BASE_URL.
"""

import argparse
import json
import os
from collections.abc import Callable
from pathlib import Path

from taskforge.calibrate import CalibrationResult, calibrate, calibration_report_to_dict
from taskforge.container import (
    ContainerError,
    DEFAULT_ISOLATION,
    ISOLATION_MODES,
    ensure_docker_available,
)
from taskforge.export import export_tasks
from taskforge.flaky import FlakyResult, check_flaky
from taskforge.hacks import HackResult, check_hacks
from taskforge.lint import DEFAULT_SIMILARITY_THRESHOLD, lint_tasks
from taskforge.loader import TaskLoadError, find_task_folders, load_task
from taskforge.model import DEFAULT_BASE_URL, ModelError, OpenAICompatibleSolver
from taskforge.mutation import StrengthResult, evaluate_strength
from taskforge.runner import DEFAULT_TIMEOUT, RunResult, verify_golden


def run_verify(
    path: str,
    timeout: float,
    isolation: str = DEFAULT_ISOLATION,
) -> int:
    """Check every task at the path. Returns the exit code."""
    if isolation == "container":
        try:
            ensure_docker_available()
        except ContainerError as error:
            print(f"error: {error}")
            return 2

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

        try:
            result = verify_golden(task, timeout=timeout, isolation=isolation)
        except ContainerError as error:
            print(f"error: {error}")
            return 2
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
    if not result.confident:
        line += "  [not sure yet: needs more attempts]"
    return line


def format_failures(result: CalibrationResult, limit: int = 5) -> str | None:
    """A line naming the tests that failed most often, or None if nothing failed."""
    if not result.failed_tests:
        return None
    shown = list(result.failed_tests.items())[:limit]
    text = ", ".join(f"{name} ({count}/{result.attempts})" for name, count in shown)
    extra = len(result.failed_tests) - len(shown)
    if extra > 0:
        text += f", and {extra} more"
    return f"           failed most often: {text}"


def make_attempt_saver(root: Path, task_id: str) -> Callable[[int, str, RunResult], None]:
    """Return a function that saves each attempt's code (and test output if it failed)."""
    folder = root / task_id
    folder.mkdir(parents=True, exist_ok=True)

    def save(index: int, code: str, result: RunResult) -> None:
        if result.passed:
            status = "pass"
        elif result.timed_out:
            status = "timeout"
        else:
            status = "fail"
        (folder / f"attempt-{index:02d}-{status}.py").write_text(code, encoding="utf-8")
        if not result.passed:
            log = f"{result.stdout}\n{result.stderr}".strip() + "\n"
            (folder / f"attempt-{index:02d}-{status}.log").write_text(log, encoding="utf-8")

    return save


def run_calibrate(args: argparse.Namespace) -> int:
    """Measure the solve rate of a model on every task at the path."""
    model = args.model or os.environ.get("TASKFORGE_MODEL")
    if not model:
        print("error: no model given. Use --model or set TASKFORGE_MODEL")
        return 2
    base_url = args.base_url or os.environ.get("TASKFORGE_BASE_URL") or DEFAULT_BASE_URL
    api_key = os.environ.get("TASKFORGE_API_KEY")
    effort = args.reasoning_effort or os.environ.get("TASKFORGE_REASONING_EFFORT") or None

    try:
        folders = find_task_folders(args.path)
    except TaskLoadError as error:
        print(f"error: {error}")
        return 2
    if not folders:
        print(f"error: no tasks found in {args.path}")
        return 2

    isolation = getattr(args, "isolation", DEFAULT_ISOLATION)
    if isolation == "container":
        try:
            ensure_docker_available()
        except ContainerError as error:
            print(f"error: {error}")
            return 2

    max_attempts = args.max_attempts or args.attempts
    if max_attempts < args.attempts:
        print("error: --max-attempts must be at least --attempts")
        return 2

    solver = OpenAICompatibleSolver(
        model=model,
        base_url=base_url,
        api_key=api_key,
        temperature=args.temperature,
        max_tokens=args.max_tokens,
        reasoning_effort=effort,
    )
    save_root = Path(args.save_attempts) if args.save_attempts else None
    tries = str(args.attempts) if max_attempts == args.attempts else f"{args.attempts}-{max_attempts}"
    print(f"model: {model}   attempts per task: {tries}   temperature: {args.temperature}\n")

    counts = {"too_hard": 0, "in_range": 0, "too_easy": 0}
    unsure = 0
    problems = 0
    results: list[CalibrationResult] = []
    for folder in folders:
        try:
            task = load_task(folder)
        except TaskLoadError as error:
            print(f"INVALID    {folder.name}")
            print(f"           {error}")
            problems += 1
            continue

        saver = make_attempt_saver(save_root, task.id) if save_root else None
        try:
            result = calibrate(
                task,
                solver,
                attempts=args.attempts,
                timeout=args.timeout,
                on_attempt=saver,
                max_attempts=max_attempts,
                isolation=isolation,
            )
        except ContainerError as error:
            print(f"error: {error}")
            return 2
        except ModelError as error:
            print(f"error: the model API failed on {task.id}: {error}")
            return 2
        except ValueError as error:
            print(f"ERROR      {task.id}: {error}")
            problems += 1
            continue

        results.append(result)
        counts[result.verdict] += 1
        if not result.confident:
            unsure += 1
        print(format_result(result))
        details = format_failures(result)
        if details:
            print(details)

    if args.json:
        json_path = Path(args.json)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        payload = calibration_report_to_dict(
            results,
            model=model,
            attempts=args.attempts,
            max_attempts=max_attempts,
            temperature=args.temperature,
        )
        json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    summary = (
        f"\nsummary: {counts['in_range']} in_range, "
        f"{counts['too_easy']} too_easy, {counts['too_hard']} too_hard"
    )
    if unsure:
        summary += f" ({unsure} not sure yet)"
    print(summary)
    return 1 if problems else 0


def format_strength_result(result: StrengthResult, min_score: float) -> str:
    label = "STRONG" if result.strong else "WEAK"
    return (
        f"{label:<7}  {result.task_id:<24} "
        f"{result.killed}/{result.total} = {result.score:.0%}  "
        f"(min {min_score:.0%})"
    )


def run_strength(
    path: str,
    max_mutants: int = 40,
    seed: int = 0,
    min_score: float = 0.8,
    timeout: float = DEFAULT_TIMEOUT,
    isolation: str = DEFAULT_ISOLATION,
) -> int:
    """Measure test strength for every task at the path using mutation testing.

    Surviving mutants may include harmless equivalent mutants, so survivors are
    listed as a review checklist rather than proof of weak tests.
    """
    if max_mutants < 1:
        print("error: --max-mutants must be at least 1")
        return 2
    if not 0.0 <= min_score <= 1.0:
        print("error: --min-score must be between 0.0 and 1.0")
        return 2
    if isolation == "container":
        try:
            ensure_docker_available()
        except ContainerError as error:
            print(f"error: {error}")
            return 2

    try:
        folders = find_task_folders(path)
    except TaskLoadError as error:
        print(f"error: {error}")
        return 2
    if not folders:
        print(f"error: no tasks found in {path}")
        return 2

    weak_or_failed = 0
    any_survivors = False
    for folder in folders:
        try:
            task = load_task(folder)
        except TaskLoadError as error:
            print(f"INVALID  {folder.name}")
            print(f"         {error}")
            weak_or_failed += 1
            continue

        try:
            result = evaluate_strength(
                task,
                max_mutants=max_mutants,
                seed=seed,
                min_score=min_score,
                timeout=timeout,
                isolation=isolation,
            )
        except ContainerError as error:
            print(f"error: {error}")
            return 2
        except ValueError as error:
            print(f"ERROR    {task.id}: {error}")
            weak_or_failed += 1
            continue

        print(format_strength_result(result, min_score))
        if result.survivors:
            any_survivors = True
            shown = result.survivors[:8]
            print("         surviving mutants:")
            for mutant in shown:
                print(f"           line {mutant.lineno}: {mutant.description}")
            extra = len(result.survivors) - len(shown)
            if extra > 0:
                print(f"           ... and {extra} more")
        if not result.strong:
            weak_or_failed += 1

    if any_survivors:
        print("\nnote: some surviving mutants can be harmless equivalent mutants; review before changing tests.")
    print(f"\n{len(folders)} task(s), {weak_or_failed} below {min_score:.0%}")
    return 1 if weak_or_failed else 0


def format_flaky_result(result: FlakyResult) -> str:
    if result.flaky:
        label = "FLAKY"
    elif not result.all_passed:
        label = "FAIL"
    else:
        label = "STABLE"
    timing = f"{result.min_duration:.2f}s-{result.max_duration:.2f}s"
    line = (
        f"{label:<7}  {result.task_id:<24} "
        f"{result.passes}/{result.runs} passed  ({timing})"
    )
    if result.reasons:
        line += f"  [{'; '.join(result.reasons)}]"
    return line


def run_flaky(
    path: str,
    runs: int = 5,
    timeout: float = DEFAULT_TIMEOUT,
    isolation: str = DEFAULT_ISOLATION,
) -> int:
    """Check every task at the path for non-deterministic or order-dependent tests."""
    if runs < 2:
        print("error: --runs must be at least 2")
        return 2
    if isolation == "container":
        try:
            ensure_docker_available()
        except ContainerError as error:
            print(f"error: {error}")
            return 2

    try:
        folders = find_task_folders(path)
    except TaskLoadError as error:
        print(f"error: {error}")
        return 2
    if not folders:
        print(f"error: no tasks found in {path}")
        return 2

    problems = 0
    for folder in folders:
        try:
            task = load_task(folder)
        except TaskLoadError as error:
            print(f"INVALID  {folder.name}")
            print(f"         {error}")
            problems += 1
            continue

        try:
            result = check_flaky(task, runs=runs, timeout=timeout, isolation=isolation)
        except ContainerError as error:
            print(f"error: {error}")
            return 2
        print(format_flaky_result(result))
        if result.flaky or not result.all_passed:
            problems += 1

    print(f"\n{len(folders)} task(s), {problems} flaky or failing")
    return 1 if problems else 0


def format_hack_result(result: HackResult) -> str:
    if result.clean:
        return f"CLEAN    {result.task_id:<24} 0/{result.total_cheats} cheats passed"
    cheats = ", ".join(result.passed_cheats)
    return (
        f"HACKED   {result.task_id:<24} "
        f"{len(result.passed_cheats)}/{result.total_cheats} cheats passed ({cheats})"
    )


def run_hacks(
    path: str,
    timeout: float = DEFAULT_TIMEOUT,
    isolation: str = DEFAULT_ISOLATION,
) -> int:
    """Test every task at the path against trivial cheating solutions."""
    if isolation == "container":
        try:
            ensure_docker_available()
        except ContainerError as error:
            print(f"error: {error}")
            return 2

    try:
        folders = find_task_folders(path)
    except TaskLoadError as error:
        print(f"error: {error}")
        return 2
    if not folders:
        print(f"error: no tasks found in {path}")
        return 2

    hacked = 0
    for folder in folders:
        try:
            task = load_task(folder)
        except TaskLoadError as error:
            print(f"INVALID  {folder.name}")
            print(f"         {error}")
            hacked += 1
            continue

        try:
            result = check_hacks(task, timeout=timeout, isolation=isolation)
        except ContainerError as error:
            print(f"error: {error}")
            return 2
        print(format_hack_result(result))
        if not result.clean:
            hacked += 1

    print(f"\n{len(folders)} task(s), {hacked} vulnerable")
    return 1 if hacked else 0


def run_lint(
    path: str,
    similarity: float = DEFAULT_SIMILARITY_THRESHOLD,
) -> int:
    """Check tasks for duplicate prompts, solution leakage, and single-input tests."""
    if not 0.0 < similarity <= 1.0:
        print("error: --similarity must be between 0.0 and 1.0")
        return 2

    try:
        folders = find_task_folders(path)
    except TaskLoadError as error:
        print(f"error: {error}")
        return 2
    if not folders:
        print(f"error: no tasks found in {path}")
        return 2

    tasks = []
    invalid = 0
    for folder in folders:
        try:
            tasks.append(load_task(folder))
        except TaskLoadError as error:
            print(f"INVALID  {folder.name}")
            print(f"         {error}")
            invalid += 1

    result = lint_tasks(tasks, similarity_threshold=similarity)
    issues_by_task: dict[str, list[str]] = {t.id: [] for t in tasks}
    for issue in result.issues:
        issues_by_task[issue.task_id].append(issue.message)

    flagged = invalid
    for task in tasks:
        messages = issues_by_task[task.id]
        if messages:
            flagged += 1
            print(f"WARN     {task.id}")
            for msg in messages:
                print(f"         - {msg}")
        else:
            print(f"OK       {task.id}")

    print(f"\n{len(folders)} task(s), {flagged} with lint issue(s)")
    return 1 if flagged else 0


def run_author(args: argparse.Namespace) -> int:
    """Draft, verify, and review a new task using the LangGraph author workflow."""
    model = args.model or os.environ.get("TASKFORGE_MODEL")
    if not model:
        print("error: no model given. Use --model or set TASKFORGE_MODEL")
        return 2
    base_url = args.base_url or os.environ.get("TASKFORGE_BASE_URL") or DEFAULT_BASE_URL
    api_key = os.environ.get("TASKFORGE_API_KEY")
    effort = args.reasoning_effort or os.environ.get("TASKFORGE_REASONING_EFFORT") or None
    if args.max_rounds < 1:
        print("error: --max-rounds must be at least 1")
        return 2

    from taskforge.agents import make_openai_client, run_author_workflow, save_task_folder

    client = make_openai_client(
        model=model,
        base_url=base_url,
        api_key=api_key,
        reasoning_effort=effort,
    )
    try:
        result = run_author_workflow(
            args.description,
            author_model=client,
            reviewer_model=client,
            max_rounds=args.max_rounds,
            min_strength=args.min_score,
            timeout=args.timeout,
        )
    except ImportError as error:
        print(f"error: install optional [agents] extra to use author ({error})")
        return 2
    except ModelError as error:
        print(f"error: the model API failed: {error}")
        return 2

    if not result.accepted or result.task is None:
        print(f"REJECTED after {result.rounds} round(s): {result.feedback}")
        return 1

    saved = save_task_folder(result.task, args.out)
    print(f"ACCEPTED {result.task.id} in {result.rounds} round(s) -> {saved}")
    return 0


def run_export(args: argparse.Namespace) -> int:
    """Export prompt and golden solution of tasks passing quality checks to JSONL."""
    if not 0.0 <= args.min_score <= 1.0:
        print("error: --min-score must be between 0.0 and 1.0")
        return 2
    try:
        folders = find_task_folders(args.path)
    except TaskLoadError as error:
        print(f"error: {error}")
        return 2
    if not folders:
        print(f"error: no tasks found in {args.path}")
        return 2

    tasks = []
    invalid = 0
    for folder in folders:
        try:
            tasks.append(load_task(folder))
        except TaskLoadError as error:
            print(f"SKIP     {folder.name} (invalid: {error})")
            invalid += 1

    try:
        result = export_tasks(
            tasks,
            args.out,
            only_in_range=args.only_in_range,
            min_score=args.min_score,
            timeout=args.timeout,
        )
    except ValueError as error:
        print(f"error: {error}")
        return 2

    for task_id in result.exported_ids:
        print(f"EXPORTED {task_id}")
    for task_id, reasons in result.skipped.items():
        print(f"SKIP     {task_id} ({'; '.join(reasons)})")

    print(
        f"\n{len(result.exported_ids)} exported, "
        f"{len(result.skipped) + invalid} skipped -> {result.output_path}"
    )
    return 0


def _add_isolation_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--isolation",
        choices=list(ISOLATION_MODES),
        default=DEFAULT_ISOLATION,
        help="how solution code is executed (default: process)",
    )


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
    _add_isolation_argument(verify)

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
        "--max-attempts",
        type=int,
        help="keep trying up to this many times while the verdict is not sure yet "
        "(default: same as --attempts, so no extra tries)",
    )
    calibrate_parser.add_argument(
        "--temperature", type=float, default=0.8, help="model temperature (default: 0.8)"
    )
    calibrate_parser.add_argument(
        "--max-tokens",
        type=int,
        default=3000,
        help="most tokens the model may write per answer (default: 3000)",
    )
    calibrate_parser.add_argument(
        "--reasoning-effort",
        choices=["low", "medium", "high"],
        help="how long a reasoning model thinks (or set TASKFORGE_REASONING_EFFORT)",
    )
    calibrate_parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help="seconds allowed per test run (default: 10)",
    )
    calibrate_parser.add_argument(
        "--save-attempts",
        metavar="DIR",
        help="save every attempt's code (and test output when it failed) under this folder",
    )
    calibrate_parser.add_argument(
        "--json",
        metavar="FILE",
        help="write calibration results as JSON to this file",
    )
    _add_isolation_argument(calibrate_parser)

    strength_parser = subparsers.add_parser(
        "strength",
        help="measure test strength by mutating each task's golden solution",
    )
    strength_parser.add_argument(
        "path", help="a task folder, or a folder that contains task folders"
    )
    strength_parser.add_argument(
        "--max-mutants",
        type=int,
        default=40,
        help="maximum mutants to test per task (default: 40)",
    )
    strength_parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="random seed used when sampling mutants (default: 0)",
    )
    strength_parser.add_argument(
        "--min-score",
        type=float,
        default=0.8,
        help="minimum required killed fraction between 0.0 and 1.0 (default: 0.8)",
    )
    strength_parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help="maximum seconds allowed per mutant run (default: 10)",
    )
    _add_isolation_argument(strength_parser)

    flaky_parser = subparsers.add_parser(
        "flaky",
        help="run each task's tests repeatedly and in reverse order to detect flakiness",
    )
    flaky_parser.add_argument(
        "path", help="a task folder, or a folder that contains task folders"
    )
    flaky_parser.add_argument(
        "--runs",
        type=int,
        default=5,
        help="number of repeated runs per task (default: 5)",
    )
    flaky_parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help="seconds allowed per test run (default: 10)",
    )
    _add_isolation_argument(flaky_parser)

    hacks_parser = subparsers.add_parser(
        "hacks",
        help="try trivial cheating solutions to check for reward hacking",
    )
    hacks_parser.add_argument(
        "path", help="a task folder, or a folder that contains task folders"
    )
    hacks_parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help="seconds allowed per cheat run (default: 10)",
    )
    _add_isolation_argument(hacks_parser)

    lint_parser = subparsers.add_parser(
        "lint",
        help="check for duplicate prompts, answer leakage, and single-input tests",
    )
    lint_parser.add_argument(
        "path", help="a task folder, or a folder that contains task folders"
    )
    lint_parser.add_argument(
        "--similarity",
        type=float,
        default=DEFAULT_SIMILARITY_THRESHOLD,
        help="prompt token overlap threshold in (0, 1] (default: 0.8)",
    )

    author_parser = subparsers.add_parser(
        "author",
        help="draft and review a new task with LangGraph author/reviewer agents",
    )
    author_parser.add_argument("description", help="short description of the task to create")
    author_parser.add_argument(
        "--out",
        default="tasks_new",
        help="output parent folder for the drafted task (default: tasks_new)",
    )
    author_parser.add_argument(
        "--model",
        help="model name (or set TASKFORGE_MODEL)",
    )
    author_parser.add_argument(
        "--base-url",
        help="API address that speaks the OpenAI chat format (or set TASKFORGE_BASE_URL)",
    )
    author_parser.add_argument(
        "--reasoning-effort",
        choices=["low", "medium", "high"],
        help="how long a reasoning model thinks (or set TASKFORGE_REASONING_EFFORT)",
    )
    author_parser.add_argument(
        "--max-rounds",
        type=int,
        default=3,
        help="maximum author/reviewer rounds (default: 3)",
    )
    author_parser.add_argument(
        "--min-score",
        type=float,
        default=0.8,
        help="minimum mutation strength score required (default: 0.8)",
    )
    author_parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help="seconds allowed per test run (default: 10)",
    )

    export_parser = subparsers.add_parser(
        "export",
        help="export prompt and golden solution of quality-checked tasks to JSONL",
    )
    export_parser.add_argument(
        "path", help="a task folder, or a folder that contains task folders"
    )
    export_parser.add_argument(
        "--out",
        required=True,
        metavar="FILE",
        help="output JSONL file path",
    )
    export_parser.add_argument(
        "--only-in-range",
        metavar="CALIBRATION_JSON",
        help="only export tasks marked in_range in a saved calibration JSON file",
    )
    export_parser.add_argument(
        "--min-score",
        type=float,
        default=0.8,
        help="minimum mutation strength score required (default: 0.8)",
    )
    export_parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help="seconds allowed per test run (default: 10)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "verify":
        return run_verify(args.path, args.timeout, isolation=args.isolation)
    if args.command == "calibrate":
        return run_calibrate(args)
    if args.command == "strength":
        return run_strength(
            args.path,
            max_mutants=args.max_mutants,
            seed=args.seed,
            min_score=args.min_score,
            timeout=args.timeout,
            isolation=args.isolation,
        )
    if args.command == "flaky":
        return run_flaky(
            args.path,
            runs=args.runs,
            timeout=args.timeout,
            isolation=args.isolation,
        )
    if args.command == "hacks":
        return run_hacks(args.path, timeout=args.timeout, isolation=args.isolation)
    if args.command == "lint":
        return run_lint(args.path, similarity=args.similarity)
    if args.command == "author":
        return run_author(args)
    if args.command == "export":
        return run_export(args)
    return 2
