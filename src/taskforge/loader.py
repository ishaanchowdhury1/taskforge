"""Load tasks from folders.

A task folder looks like this (the folder name is the task id):

    reverse-string/
        task.json          {"title": "...", "tags": ["..."]}
        prompt.md
        solution.py
        test_solution.py
"""

import json
from pathlib import Path

from pydantic import ValidationError

from taskforge.schema import Task

REQUIRED_FILES = ("task.json", "prompt.md", "solution.py", "test_solution.py")


class TaskLoadError(ValueError):
    """Raised when a task folder is missing files or has invalid content."""


def load_task(folder: str | Path) -> Task:
    """Read one task folder and return a validated Task."""
    folder = Path(folder)
    if not folder.is_dir():
        raise TaskLoadError(f"{folder} is not a folder")

    missing = [name for name in REQUIRED_FILES if not (folder / name).is_file()]
    if missing:
        raise TaskLoadError(f"{folder.name}: missing file(s): {', '.join(missing)}")

    try:
        meta = json.loads((folder / "task.json").read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise TaskLoadError(f"{folder.name}: task.json is not valid JSON ({error})") from error
    if not isinstance(meta, dict):
        raise TaskLoadError(f"{folder.name}: task.json must contain a JSON object")

    try:
        return Task(
            id=folder.name,
            title=meta.get("title", ""),
            prompt=(folder / "prompt.md").read_text(encoding="utf-8").strip(),
            golden_solution=(folder / "solution.py").read_text(encoding="utf-8"),
            tests=(folder / "test_solution.py").read_text(encoding="utf-8"),
            tags=meta.get("tags", []),
        )
    except ValidationError as error:
        raise TaskLoadError(f"{folder.name}: {error}") from error


def find_task_folders(path: str | Path) -> list[Path]:
    """Return the task folders at a path.

    If the path is itself a task folder, return just that one. Otherwise
    return every sub-folder that contains a task.json, sorted by name.
    """
    path = Path(path)
    if (path / "task.json").is_file():
        return [path]
    if not path.is_dir():
        raise TaskLoadError(f"{path} is not a folder")
    return sorted(p for p in path.iterdir() if p.is_dir() and (p / "task.json").is_file())
