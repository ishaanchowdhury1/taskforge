import re
from pathlib import Path

import taskforge

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_public_exports_are_available():
    expected = {
        "CalibrationResult",
        "FlakyResult",
        "HackResult",
        "LintIssue",
        "LintResult",
        "ModelError",
        "Mutant",
        "OpenAICompatibleSolver",
        "RunResult",
        "StrengthResult",
        "Task",
        "TaskLoadError",
        "build_cheat_solutions",
        "calibrate",
        "check_flaky",
        "check_hacks",
        "check_single_input_tests",
        "check_solution_leakage",
        "classify",
        "evaluate_strength",
        "find_duplicate_prompts",
        "find_task_folders",
        "generate_mutants",
        "is_confident",
        "lint_tasks",
        "load_task",
        "prompt_similarity",
        "run_task",
        "verify_golden",
        "wilson_interval",
    }
    assert expected.issubset(set(taskforge.__all__))
    for name in taskforge.__all__:
        assert hasattr(taskforge, name)


def test_readme_python_api_example_runs(monkeypatch):
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    match = re.search(
        r"## Python API\s+```python\n(.*?)```",
        readme,
        re.DOTALL,
    )
    assert match is not None, "Python API example missing from README.md"
    snippet = match.group(1)

    monkeypatch.chdir(REPO_ROOT)
    namespace: dict = {}
    exec(compile(snippet, "README.md", "exec"), namespace)
    assert isinstance(namespace["task"], taskforge.Task)
