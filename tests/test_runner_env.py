from taskforge.runner import run_task
from taskforge.schema import Task


def make_task():
    return Task(
        id="env-check",
        title="Check the environment",
        prompt="Write a function answer() that returns 42.",
        golden_solution="def answer():\n    return 42\n",
        tests=(
            "import os\n"
            "from solution import answer\n\n\n"
            "def test_answer():\n"
            "    assert answer() == 42\n\n\n"
            "def test_secrets_are_not_visible():\n"
            "    assert 'TASKFORGE_API_KEY' not in os.environ\n"
            "    assert 'MY_SECRET_TOKEN' not in os.environ\n"
            "    assert 'PATH' in os.environ\n"
        ),
    )


def test_secrets_are_hidden_from_solutions(monkeypatch):
    monkeypatch.setenv("TASKFORGE_API_KEY", "super-secret")
    monkeypatch.setenv("MY_SECRET_TOKEN", "also-secret")
    result = run_task(make_task())
    assert result.passed, result.stdout
