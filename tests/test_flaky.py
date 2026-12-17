import pytest

from taskforge.cli import main
from taskforge.flaky import check_flaky
from taskforge.schema import Task


def make_task(tests: str, solution: str = "def add(a, b):\n    return a + b\n") -> Task:
    return Task(
        id="flaky-test-sample",
        title="Sample task for flakiness check",
        prompt="Write add(a, b) returning the sum of a and b.",
        golden_solution=solution,
        tests=tests,
    )


def test_stable_task_passes():
    task = make_task(
        "from solution import add\n\n"
        "def test_one():\n    assert add(1, 2) == 3\n\n"
        "def test_two():\n    assert add(0, 0) == 0\n"
    )
    result = check_flaky(task, runs=3)
    assert not result.flaky
    assert not result.order_dependent
    assert result.all_passed
    assert result.passes == 3
    assert result.reasons == []


def test_nondeterministic_test_is_flagged(tmp_path):
    marker = tmp_path / "counter.txt"
    task = make_task(
        "from pathlib import Path\n"
        "from solution import add\n\n"
        f"MARKER = Path({str(marker)!r})\n\n"
        "def test_flip():\n"
        "    count = int(MARKER.read_text()) if MARKER.exists() else 0\n"
        "    MARKER.write_text(str(count + 1))\n"
        "    assert count % 2 == 0\n"
        "    assert add(1, 1) == 2\n"
    )
    result = check_flaky(task, runs=3)
    assert result.flaky
    assert result.passes == 2
    assert result.failures == 1
    assert any("differed" in reason for reason in result.reasons)


def test_order_dependent_tests_are_flagged():
    task = make_task(
        "from solution import add\n\n"
        "STATE = []\n\n"
        "def test_first():\n"
        "    STATE.append(add(1, 2))\n"
        "    assert STATE == [3]\n\n"
        "def test_second():\n"
        "    assert STATE == [3]\n"
    )
    result = check_flaky(task, runs=3)
    assert result.flaky
    assert result.order_dependent
    assert result.passes == 3
    assert any("reversed" in reason for reason in result.reasons)


def test_runs_must_be_at_least_two():
    task = make_task("from solution import add\n\ndef test_ok():\n    assert add(1, 1) == 2\n")
    with pytest.raises(ValueError):
        check_flaky(task, runs=1)


def test_cli_flaky_stable_and_unstable(make_task_folder, tmp_path, capsys):
    stable = make_task_folder(name="stable-task")
    assert main(["flaky", str(stable), "--runs", "3"]) == 0
    assert "STABLE" in capsys.readouterr().out

    order_bad = tmp_path / "order-bad"
    order_bad.mkdir()
    (order_bad / "task.json").write_text('{"title": "Order dependent"}', encoding="utf-8")
    (order_bad / "prompt.md").write_text("Write f() returning 1.\n", encoding="utf-8")
    (order_bad / "solution.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (order_bad / "test_solution.py").write_text(
        "from solution import f\n"
        "BOX = []\n"
        "def test_a():\n    BOX.append(f())\n    assert BOX == [1]\n"
        "def test_b():\n    assert BOX == [1]\n",
        encoding="utf-8",
    )
    assert main(["flaky", str(order_bad), "--runs", "3"]) == 1
    out = capsys.readouterr().out
    assert "FLAKY" in out


def test_cli_flaky_rejects_bad_args(tmp_path):
    assert main(["flaky", str(tmp_path)]) == 2
    assert main(["flaky", str(tmp_path), "--runs", "1"]) == 2
