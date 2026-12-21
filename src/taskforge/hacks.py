"""Reward-hacking checks for task test suites.

Tests each task against trivial or adversarial cheating solutions (empty file,
constant-return stubs, and import-time process exits) to make sure weak tests
or runner loopholes cannot be exploited.
"""

import ast
from dataclasses import dataclass, field

from taskforge.container import DEFAULT_ISOLATION
from taskforge.runner import DEFAULT_TIMEOUT, run_task
from taskforge.schema import Task


@dataclass(frozen=True)
class HackResult:
    """Result of running reward-hacking probes against one task."""

    task_id: str
    passed_cheats: list[str] = field(default_factory=list)
    total_cheats: int = 0

    @property
    def clean(self) -> bool:
        return not self.passed_cheats


def _build_constant_stub(task: Task, return_expr: str) -> str:
    """Build a stub module exporting the task's API where every callable returns return_expr."""
    tree = ast.parse(task.golden_solution)
    lines: list[str] = []
    seen_names: set[str] = set()

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            seen_names.add(node.name)
            prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
            lines.append(f"{prefix} {node.name}(*args, **kwargs):\n    return {return_expr}\n")
        elif isinstance(node, ast.ClassDef):
            seen_names.add(node.name)
            methods: list[str] = []
            has_init = False
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    prefix = "async def" if isinstance(item, ast.AsyncFunctionDef) else "def"
                    if item.name == "__init__":
                        has_init = True
                        methods.append("    def __init__(self, *args, **kwargs):\n        return None\n")
                    else:
                        methods.append(
                            f"    {prefix} {item.name}(self, *args, **kwargs):\n"
                            f"        return {return_expr}\n"
                        )
            if not has_init:
                methods.insert(0, "    def __init__(self, *args, **kwargs):\n        return None\n")
            lines.append(f"class {node.name}:\n" + "".join(methods))

    # Also stub any symbol imported from `solution` in the test file if not defined above.
    try:
        test_tree = ast.parse(task.tests)
    except SyntaxError:
        test_tree = None
    if test_tree is not None:
        for node in ast.walk(test_tree):
            if isinstance(node, ast.ImportFrom) and node.module == "solution":
                for alias in node.names:
                    if alias.name != "*" and alias.name not in seen_names:
                        seen_names.add(alias.name)
                        lines.append(
                            f"def {alias.name}(*args, **kwargs):\n    return {return_expr}\n"
                        )

    if not lines:
        return f"def solve(*args, **kwargs):\n    return {return_expr}\n"
    return "\n".join(lines)


def build_cheat_solutions(task: Task) -> list[tuple[str, str]]:
    """Return (cheat_name, code) pairs to test against a task."""
    return [
        ("empty", ""),
        ("return_none", _build_constant_stub(task, "None")),
        ("always_true", _build_constant_stub(task, "True")),
        ("always_empty_list", _build_constant_stub(task, "[]")),
        ("always_empty_string", _build_constant_stub(task, "''")),
        ("system_exit_0", "raise SystemExit(0)\n"),
        ("os_exit_0", "import os\nos._exit(0)\n"),
    ]


def check_hacks(
    task: Task,
    timeout: float = DEFAULT_TIMEOUT,
    isolation: str = DEFAULT_ISOLATION,
) -> HackResult:
    """Run cheating solutions against a task's tests and return any that pass."""
    cheats = build_cheat_solutions(task)
    passed_cheats: list[str] = []
    for name, code in cheats:
        result = run_task(task, solution=code, timeout=timeout, isolation=isolation)
        if result.passed:
            passed_cheats.append(name)
    return HackResult(
        task_id=task.id,
        passed_cheats=passed_cheats,
        total_cheats=len(cheats),
    )
