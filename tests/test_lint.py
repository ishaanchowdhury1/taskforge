import pytest

from taskforge.cli import main
from taskforge.lint import lint_tasks, prompt_similarity
from taskforge.schema import Task


def make_task(
    task_id: str = "sample-task",
    prompt: str = "Write a function add(a, b) that returns the sum of two numbers.",
    golden_solution: str = "def add(a, b):\n    return a + b\n",
    tests: str = (
        "from solution import add\n\n"
        "def test_add():\n    assert add(1, 2) == 3\n    assert add(-1, 1) == 0\n"
    ),
) -> Task:
    return Task(
        id=task_id,
        title="Sample task",
        prompt=prompt,
        golden_solution=golden_solution,
        tests=tests,
    )


def test_clean_tasks_pass_lint():
    task_a = make_task(task_id="add-numbers")
    task_b = make_task(
        task_id="reverse-words",
        prompt="Write reverse_words(text) to reverse the order of space-separated words.",
        golden_solution="def reverse_words(text):\n    return ' '.join(reversed(text.split()))\n",
        tests=(
            "from solution import reverse_words\n\n"
            "def test_words():\n"
            "    assert reverse_words('a b') == 'b a'\n"
            "    assert reverse_words('one') == 'one'\n"
        ),
    )
    result = lint_tasks([task_a, task_b])
    assert result.clean
    assert result.issues == []


def test_duplicate_prompts_are_flagged():
    t1 = make_task(
        task_id="task-one",
        prompt="Write a function parse_csv(line) that splits comma-separated fields and handles quotes.",
    )
    t2 = make_task(
        task_id="task-two",
        prompt="Write a function parse_csv(line) that splits comma-separated fields and handles quotes cleanly.",
    )
    assert prompt_similarity(t1.prompt, t2.prompt) >= 0.8
    result = lint_tasks([t1, t2])
    assert not result.clean
    kinds = {issue.kind for issue in result.issues}
    assert "duplicate_prompt" in kinds


def test_solution_leakage_in_prompt_is_flagged():
    solution = (
        "def slugify(text):\n"
        "    cleaned = ''.join(c.lower() if c.isalnum() else '-' for c in text)\n"
        "    return '-'.join(part for part in cleaned.split('-') if part)\n"
    )
    leaky_prompt = (
        "Write slugify(text) using:\n"
        "cleaned = ''.join(c.lower() if c.isalnum() else '-' for c in text)\n"
        "return '-'.join(part for part in cleaned.split('-') if part)\n"
    )
    task = make_task(
        task_id="slugify",
        prompt=leaky_prompt,
        golden_solution=solution,
        tests=(
            "from solution import slugify\n\n"
            "def test_slug():\n"
            "    assert slugify('Hello World!') == 'hello-world'\n"
            "    assert slugify('  a  b ') == 'a-b'\n"
        ),
    )
    result = lint_tasks([task])
    assert not result.clean
    assert [i.kind for i in result.issues] == ["solution_leakage"]


def test_single_hardcoded_input_is_flagged():
    task = make_task(
        task_id="single-input",
        tests=(
            "from solution import add\n\n"
            "def test_only_one():\n"
            "    assert add(1, 2) == 3\n"
        ),
    )
    result = lint_tasks([task])
    assert not result.clean
    assert [i.kind for i in result.issues] == ["single_input_test"]


def test_parametrized_single_call_is_not_flagged():
    task = make_task(
        task_id="parametrized-ok",
        tests=(
            "import pytest\n"
            "from solution import add\n\n"
            "@pytest.mark.parametrize('a, b, expected', [(1, 2, 3), (0, 0, 0)])\n"
            "def test_many(a, b, expected):\n"
            "    assert add(a, b) == expected\n"
        ),
    )
    result = lint_tasks([task])
    assert result.clean


def test_zero_arg_method_called_multiple_times_is_not_flagged():
    task = make_task(
        task_id="zero-arg-ok",
        golden_solution=(
            "class Bag:\n"
            "    def __init__(self):\n        self.n = 0\n"
            "    def inc(self):\n        self.n += 1\n"
            "    def count(self):\n        return self.n\n"
        ),
        tests=(
            "from solution import Bag\n\n"
            "def test_bag():\n"
            "    b = Bag()\n"
            "    assert b.count() == 0\n"
            "    b.inc()\n"
            "    b.inc()\n"
            "    assert b.count() == 2\n"
        ),
    )
    result = lint_tasks([task])
    assert result.clean


def test_cli_lint_exit_codes(make_task_folder, tmp_path, capsys):
    # Default fixture only tests reverse('abc'), so lint flags single hard-coded input.
    folder = make_task_folder(name="single-input-task")
    assert main(["lint", str(folder)]) == 1
    assert "one hard-coded input" in capsys.readouterr().out

    good = tmp_path / "good-task"
    good.mkdir()
    (good / "task.json").write_text('{"title": "Good task"}', encoding="utf-8")
    (good / "prompt.md").write_text("Write double(n) returning 2 * n.\n", encoding="utf-8")
    (good / "solution.py").write_text("def double(n):\n    return n * 2\n", encoding="utf-8")
    (good / "test_solution.py").write_text(
        "from solution import double\n\n"
        "def test_double():\n    assert double(2) == 4\n    assert double(-3) == -6\n",
        encoding="utf-8",
    )
    assert main(["lint", str(good)]) == 0
    assert "OK" in capsys.readouterr().out
    assert main(["lint", str(tmp_path / "missing")]) == 2
    assert main(["lint", str(good), "--similarity", "1.5"]) == 2
