from taskforge.cli import main
from taskforge.mutation import evaluate_strength, generate_mutants
from taskforge.schema import Task


def make_task(golden_solution: str, tests: str, task_id: str = "sample-task") -> Task:
    return Task(
        id=task_id,
        title="Sample task",
        prompt="Implement the required helper functions accurately.",
        golden_solution=golden_solution,
        tests=tests,
    )


def test_generate_mutants_covers_all_operators():
    code = (
        "def check(a, b, items):\n"
        "    if a < b and a <= b and a > 0 and a >= 1 and a == b and a != 2:\n"
        "        pass\n"
        "    if a in items and b not in items:\n"
        "        pass\n"
        "    x = a + b - 1\n"
        "    y = a * b // 2\n"
        "    z = a % 3\n"
        "    x += 1\n"
        "    y -= 2\n"
        "    flag = True or False\n"
        "    return not flag\n"
    )
    mutants = generate_mutants(code)
    descriptions = [m.description for m in mutants]

    for expected in [
        "< -> <=",
        "<= -> <",
        "> -> >=",
        ">= -> >",
        "== -> !=",
        "!= -> ==",
        "in -> not in",
        "not in -> in",
        "and -> or",
        "or -> and",
        "+ -> -",
        "- -> +",
        "* -> //",
        "// -> *",
        "% -> //",
        "+= -> -=",
        "-= -> +=",
        "removed 'not'",
        "True -> False",
        "False -> True",
        "0 -> 1",
        "1 -> 2",
    ]:
        assert expected in descriptions

    # Booleans must only flip True<->False, not increment as ints.
    assert "True -> 2" not in descriptions
    assert "False -> 1" not in descriptions


def test_evaluate_strength_strong_suite():
    task = make_task(
        golden_solution=(
            "def classify_sign(n):\n"
            "    if n < 0:\n"
            "        return -1\n"
            "    if n == 0:\n"
            "        return 0\n"
            "    return 1\n"
        ),
        tests=(
            "from solution import classify_sign\n\n\n"
            "def test_sign():\n"
            "    assert classify_sign(-5) == -1\n"
            "    assert classify_sign(0) == 0\n"
            "    assert classify_sign(5) == 1\n"
        ),
    )
    result = evaluate_strength(task, min_score=0.8)
    assert result.total > 0
    assert result.killed == result.total
    assert result.score == 1.0
    assert result.strong
    assert result.survivors == []


def test_evaluate_strength_weak_suite_reports_survivors():
    task = make_task(
        golden_solution=(
            "def is_even_positive(n):\n"
            "    return n > 0 and n % 2 == 0\n"
        ),
        tests=(
            "from solution import is_even_positive\n\n\n"
            "def test_only_one():\n"
            "    assert is_even_positive(4) is True\n"
        ),
    )
    result = evaluate_strength(task, min_score=0.8)
    assert not result.strong
    assert result.score < 0.8
    assert len(result.survivors) > 0
    assert all(m.lineno >= 1 for m in result.survivors)


def test_seeded_sampling_is_repeatable():
    lines = ["def f(x):"]
    for i in range(30):
        lines.append(f"    if x == {i}: return {i + 1}")
    lines.append("    return 0")
    code = "\n".join(lines) + "\n"
    tests = "from solution import f\n\ndef test_f():\n    assert f(999) == 0\n"
    task = make_task(code, tests)

    first = evaluate_strength(task, max_mutants=10, seed=42, min_score=0.0)
    second = evaluate_strength(task, max_mutants=10, seed=42, min_score=0.0)
    assert first.total == 10
    assert first.possible_mutants > 10
    assert [m.code for m in first.survivors] == [m.code for m in second.survivors]


def test_timeout_mutant_counts_as_killed():
    # Mutating -= 1 to += 1 causes an infinite loop, which must time out and be killed.
    task = make_task(
        golden_solution=(
            "def countdown(n):\n"
            "    steps = 0\n"
            "    while n > 0:\n"
            "        n -= 1\n"
            "        steps += 1\n"
            "    return steps\n"
        ),
        tests=(
            "from solution import countdown\n\n\n"
            "def test_countdown():\n"
            "    assert countdown(3) == 3\n"
            "    assert countdown(0) == 0\n"
        ),
    )
    result = evaluate_strength(task, min_score=0.5, timeout=5.0)
    assert any(m.description == "-= -> +=" for m in generate_mutants(task.golden_solution))
    assert not any(m.description == "-= -> +=" for m in result.survivors)


def test_broken_golden_solution_raises():
    task = make_task(
        golden_solution="def f():\n    return 1\n",
        tests="from solution import f\n\ndef test_f():\n    assert f() == 2\n",
    )
    try:
        evaluate_strength(task)
        assert False, "expected ValueError"
    except ValueError as error:
        assert "golden solution" in str(error)


def test_cli_strength_passes_and_caps_survivors_at_eight(make_task_folder, tmp_path, capsys):
    strong_folder = make_task_folder(
        name="strong-task",
        solution="def reverse(s):\n    return s[::-1]\n",
    )
    assert main(["strength", str(strong_folder), "--min-score", "0.8"]) == 0
    out = capsys.readouterr().out
    assert "STRONG" in out
    assert "strong-task" in out

    # Create a weak task with > 8 mutants where tests only check one case.
    lines = ["def calc(x):"]
    for i in range(1, 12):
        lines.append(f"    if x == {i}: return {i}")
    lines.append("    return 0")
    weak_folder = tmp_path / "weak-task"
    weak_folder.mkdir()
    (weak_folder / "task.json").write_text('{"title": "Weak task"}', encoding="utf-8")
    (weak_folder / "prompt.md").write_text("Write calc(x) returning x or 0.\n", encoding="utf-8")
    (weak_folder / "solution.py").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (weak_folder / "test_solution.py").write_text(
        "from solution import calc\n\ndef test_zero():\n    assert calc(0) == 0\n",
        encoding="utf-8",
    )

    code = main(["strength", str(weak_folder), "--max-mutants", "40", "--min-score", "0.8"])
    out = capsys.readouterr().out
    assert code == 1
    assert "WEAK" in out
    assert "surviving mutants:" in out
    assert "... and " in out
    assert "equivalent mutants" in out


def test_cli_strength_rejects_bad_args(tmp_path):
    assert main(["strength", str(tmp_path)]) == 2
    assert main(["strength", str(tmp_path), "--max-mutants", "0"]) == 2
    assert main(["strength", str(tmp_path), "--min-score", "1.5"]) == 2
