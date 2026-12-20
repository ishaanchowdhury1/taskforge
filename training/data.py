"""Dataset loading and prompt formatting helpers for TaskForge training scripts."""

import json
from pathlib import Path
from typing import Any

from taskforge.loader import find_task_folders, load_task
from taskforge.model import SYSTEM_PROMPT
from taskforge.schema import Task


def load_jsonl_examples(path: str | Path) -> list[dict[str, Any]]:
    """Read exported JSONL records produced by ``taskforge export``."""
    jsonl_path = Path(path)
    records: list[dict[str, Any]] = []
    for line_no, raw_line in enumerate(jsonl_path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        item = json.loads(stripped)
        if "prompt" not in item or "golden_solution" not in item:
            raise ValueError(f"{jsonl_path}:{line_no} missing 'prompt' or 'golden_solution'")
        records.append(item)
    return records


def format_sft_example(record: dict[str, Any]) -> dict[str, Any]:
    """Convert an exported task record into chat messages and plain prompt/completion text."""
    user_prompt = (
        f"{record['prompt']}\n\n"
        "Your code will be saved as solution.py and tested with pytest."
    )
    completion = f"```python\n{record['golden_solution'].rstrip()}\n```"
    return {
        "task_id": record.get("task_id", ""),
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
            {"role": "assistant", "content": completion},
        ],
        "prompt": user_prompt,
        "completion": completion,
    }


def load_tasks_by_id(tasks_dir: str | Path) -> dict[str, Task]:
    """Load all tasks under ``tasks_dir`` keyed by ``task.id``."""
    folders = find_task_folders(tasks_dir)
    return {task.id: task for task in (load_task(folder) for folder in folders)}


def build_grpo_prompts(
    tasks_dir: str | Path,
    allowed_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Build prompt records for GRPO rollouts from verified task folders."""
    tasks = load_tasks_by_id(tasks_dir)
    rows: list[dict[str, Any]] = []
    for task_id, task in sorted(tasks.items()):
        if allowed_ids is not None and task_id not in allowed_ids:
            continue
        rows.append(
            {
                "task_id": task_id,
                "prompt": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": (
                            f"{task.prompt}\n\n"
                            "Your code will be saved as solution.py and tested with pytest."
                        ),
                    },
                ],
            }
        )
    return rows
