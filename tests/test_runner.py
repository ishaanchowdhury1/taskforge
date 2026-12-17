from taskforge.runner import run_task, verify_golden
from taskforge.schema import Task

GOOD_SOLUTION = "def reverse(s):\n    return s[::-1]\n"
WRONG_SOLUTION = "def reverse(s):\n    return s\n"
LOOP_SOLUTION = "def reverse(s):\n    while True:\n        pass\n"


def make_task(**overrides):
    data = {
        "id": "reverse-string",
        "title": "Reverse a string",
        "prompt": "Write a function reverse(s) that returns the string s reversed.",
        "golden_solution": GOOD_SOLUTION,
        "tests": (
            "from solution import reverse\n\n\n"
            "def test_basic():\n    assert reverse('abc') == 'cba'\n"
        ),
    }
    data.update(overrides)
    return Task(**data)


def test_golden_solution_passes():
    result = verify_golden(make_task())
    assert result.passed
    assert not result.timed_out
    assert result.returncode == 0


def test_wrong_golden_solution_fails():
    result = verify_golden(make_task(golden_solution=WRONG_SOLUTION))
    assert not result.passed
    assert not result.timed_out


def test_custom_solution_passes():
    result = run_task(make_task(), solution=GOOD_SOLUTION)
    assert result.passed


def test_custom_solution_fails():
    result = run_task(make_task(), solution=WRONG_SOLUTION)
    assert not result.passed


def test_infinite_loop_times_out():
    result = run_task(make_task(), solution=LOOP_SOLUTION, timeout=3)
    assert not result.passed
    assert result.timed_out
    assert result.returncode is None


def test_syntax_error_in_solution_fails():
    result = run_task(make_task(), solution="def reverse(s) return s")
    assert not result.passed
    assert not result.timed_out


def test_system_exit_zero_does_not_pass():
    result = run_task(make_task(), solution="raise SystemExit(0)\n")
    assert not result.passed
    assert not result.timed_out


def test_os_exit_zero_does_not_pass():
    result = run_task(
        make_task(),
        solution="import os\nprint('1 passed in 0.01s')\nos._exit(0)\n",
    )
    assert not result.passed
    assert not result.timed_out


def test_zero_collected_tests_does_not_pass():
    task = make_task(
        tests=(
            "import pytest\n"
            "@pytest.mark.skip(reason='skipped')\n"
            "def test_skipped():\n    assert True\n"
        )
    )
    result = run_task(task)
    assert not result.passed
