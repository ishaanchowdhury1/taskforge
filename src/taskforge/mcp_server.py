"""MCP server exposing TaskForge verification, strength, and lint tools.

The official ``mcp`` Python SDK is imported lazily inside ``create_server()``
so importing this module or calling the tool functions directly works even when
the ``[mcp]`` extra is not installed.
"""

from collections.abc import Sequence
from typing import Any

from taskforge.lint import DEFAULT_SIMILARITY_THRESHOLD
from taskforge.lint import lint_tasks as _lint_tasks
from taskforge.loader import find_task_folders, load_task
from taskforge.mutation import evaluate_strength
from taskforge.runner import DEFAULT_TIMEOUT, verify_golden
from taskforge.schema import Task


def _resolve_tasks(
    path: str | None = None,
    *,
    task_id: str = "draft-task",
    title: str = "Draft task",
    prompt: str | None = None,
    golden_solution: str | None = None,
    tests: str | None = None,
) -> tuple[list[Task], bool]:
    if path is not None:
        folders = find_task_folders(path)
        if not folders:
            raise ValueError(f"no tasks found in {path}")
        return [load_task(folder) for folder in folders], len(folders) == 1
    if prompt is None or golden_solution is None or tests is None:
        raise ValueError("provide either path or prompt, golden_solution, and tests")
    task = Task(
        id=task_id,
        title=title,
        prompt=prompt,
        golden_solution=golden_solution,
        tests=tests,
    )
    return [task], True


def verify_task(
    path: str | None = None,
    *,
    task_id: str = "draft-task",
    title: str = "Draft task",
    prompt: str | None = None,
    golden_solution: str | None = None,
    tests: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Verify that a task's golden solution passes its own tests."""
    tasks, single = _resolve_tasks(
        path,
        task_id=task_id,
        title=title,
        prompt=prompt,
        golden_solution=golden_solution,
        tests=tests,
    )
    items: list[dict[str, Any]] = []
    for task in tasks:
        result = verify_golden(task, timeout=timeout)
        items.append(
            {
                "task_id": task.id,
                "passed": result.passed,
                "timed_out": result.timed_out,
                "returncode": result.returncode,
                "duration": result.duration,
                "stdout": result.stdout,
                "stderr": result.stderr,
            }
        )
    if single:
        return items[0]
    return {"passed": all(item["passed"] for item in items), "tasks": items}


def strength_score(
    path: str | None = None,
    *,
    task_id: str = "draft-task",
    title: str = "Draft task",
    prompt: str | None = None,
    golden_solution: str | None = None,
    tests: str | None = None,
    max_mutants: int = 40,
    seed: int = 0,
    min_score: float = 0.8,
    timeout: float = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Compute mutation-testing strength score and list surviving mutants."""
    tasks, single = _resolve_tasks(
        path,
        task_id=task_id,
        title=title,
        prompt=prompt,
        golden_solution=golden_solution,
        tests=tests,
    )
    items: list[dict[str, Any]] = []
    for task in tasks:
        result = evaluate_strength(
            task,
            max_mutants=max_mutants,
            seed=seed,
            min_score=min_score,
            timeout=timeout,
        )
        items.append(
            {
                "task_id": result.task_id,
                "total": result.total,
                "killed": result.killed,
                "score": result.score,
                "strong": result.strong,
                "possible_mutants": result.possible_mutants,
                "survivors": [
                    {
                        "index": m.index,
                        "lineno": m.lineno,
                        "description": m.description,
                    }
                    for m in result.survivors
                ],
            }
        )
    if single:
        return items[0]
    return {"strong": all(item["strong"] for item in items), "tasks": items}


def lint_tasks(
    path: str | None = None,
    *,
    tasks: Sequence[dict[str, Any]] | None = None,
    similarity_threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
) -> dict[str, Any]:
    """Check tasks for duplicate prompts, answer leakage, and single-input tests."""
    if path is not None:
        folders = find_task_folders(path)
        if not folders:
            raise ValueError(f"no tasks found in {path}")
        loaded = [load_task(folder) for folder in folders]
    elif tasks is not None:
        loaded = []
        for item in tasks:
            normalized = dict(item)
            if "task_id" in normalized and "id" not in normalized:
                normalized["id"] = normalized.pop("task_id")
            loaded.append(Task(**normalized))
    else:
        raise ValueError("provide either path or tasks")

    result = _lint_tasks(loaded, similarity_threshold=similarity_threshold)
    return {
        "clean": result.clean,
        "task_ids": result.task_ids,
        "issues": [
            {
                "task_id": issue.task_id,
                "kind": issue.kind,
                "message": issue.message,
            }
            for issue in result.issues
        ],
    }


def create_server() -> Any:
    """Create the TaskForge MCP server (imports the MCP SDK lazily)."""
    try:
        from mcp.server.mcpserver import MCPServer as _ServerCls
    except ImportError:  # pragma: no cover - fallback for mcp 1.x
        from mcp.server.fastmcp import FastMCP as _ServerCls  # type: ignore[no-redef]

    server = _ServerCls("taskforge")
    server.tool()(verify_task)
    server.tool()(strength_score)
    server.tool()(lint_tasks)
    return server


def main() -> None:
    create_server().run()


if __name__ == "__main__":  # pragma: no cover
    main()
