"""Export verified, high-quality tasks to JSONL for fine-tuning and evaluation."""

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from taskforge.flaky import check_flaky
from taskforge.hacks import check_hacks
from taskforge.lint import lint_tasks
from taskforge.mutation import evaluate_strength
from taskforge.runner import DEFAULT_TIMEOUT, verify_golden
from taskforge.schema import Task


@dataclass(frozen=True)
class ExportResult:
    """Summary of exported and skipped tasks."""

    output_path: Path
    exported_ids: list[str] = field(default_factory=list)
    skipped: dict[str, list[str]] = field(default_factory=dict)


def load_in_range_ids(calibration_path: str | Path) -> set[str]:
    """Read a saved calibration JSON file and return task IDs whose verdict is in_range."""
    path = Path(calibration_path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"could not read calibration JSON {path}: {error}") from error

    if isinstance(payload, dict):
        items = payload.get("results")
        if not isinstance(items, list):
            raise ValueError(f"calibration JSON {path} must contain a 'results' list")
    elif isinstance(payload, list):
        items = payload
    else:
        raise ValueError(f"calibration JSON {path} has unexpected format")

    in_range: set[str] = set()
    for item in items:
        if not isinstance(item, dict) or "task_id" not in item:
            raise ValueError(f"invalid result entry in calibration JSON {path}")
        if item.get("verdict") == "in_range":
            in_range.add(str(item["task_id"]))
    return in_range


def export_tasks(
    tasks: Sequence[Task],
    out_path: str | Path,
    *,
    only_in_range: str | Path | None = None,
    min_score: float = 0.8,
    max_mutants: int = 40,
    flaky_runs: int = 2,
    timeout: float = DEFAULT_TIMEOUT,
) -> ExportResult:
    """Write prompt and golden solution JSONL rows for tasks passing quality checks."""
    allowed_ids: set[str] | None = None
    if only_in_range is not None:
        allowed_ids = load_in_range_ids(only_in_range)

    candidates: list[Task] = []
    skipped: dict[str, list[str]] = {}
    for task in tasks:
        if allowed_ids is not None and task.id not in allowed_ids:
            skipped[task.id] = ["not in_range in calibration report"]
            continue
        candidates.append(task)

    lint_result = lint_tasks(candidates)
    lint_by_task: dict[str, list[str]] = {}
    for issue in lint_result.issues:
        lint_by_task.setdefault(issue.task_id, []).append(issue.message)

    exported_rows: list[dict[str, Any]] = []
    exported_ids: list[str] = []

    for task in candidates:
        reasons: list[str] = []
        golden = verify_golden(task, timeout=timeout)
        if not golden.passed:
            reasons.append("golden solution failed tests")
        else:
            strength = evaluate_strength(
                task,
                max_mutants=max_mutants,
                min_score=min_score,
                timeout=timeout,
            )
            if not strength.strong:
                reasons.append(f"strength {strength.score:.0%} < {min_score:.0%}")

            flaky = check_flaky(task, runs=flaky_runs, timeout=timeout)
            if flaky.flaky or not flaky.all_passed:
                reasons.append("flaky or failing tests")

        hacks = check_hacks(task, timeout=timeout)
        if not hacks.clean:
            reasons.append(f"reward hacks passed: {', '.join(hacks.passed_cheats)}")

        if task.id in lint_by_task:
            reasons.extend(lint_by_task[task.id])

        if reasons:
            skipped[task.id] = reasons
            continue

        exported_ids.append(task.id)
        exported_rows.append(
            {
                "task_id": task.id,
                "title": task.title,
                "tags": list(task.tags),
                "prompt": task.prompt,
                "golden_solution": task.golden_solution,
            }
        )

    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    content = "".join(json.dumps(row) + "\n" for row in exported_rows)
    destination.write_text(content, encoding="utf-8")

    return ExportResult(
        output_path=destination,
        exported_ids=exported_ids,
        skipped=skipped,
    )
