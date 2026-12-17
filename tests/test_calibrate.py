import pytest

from taskforge.calibrate import calibrate, classify, wilson_interval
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


def make_solver(pattern):
    """A fake solver that is right or wrong following the pattern, again and again."""
    calls = {"n": 0}

    def solver(task):
        index = calls["n"]
        calls["n"] += 1
        return GOOD_SOLUTION if pattern[index % len(pattern)] else WRONG_SOLUTION

    return solver


def test_wilson_interval_with_zero_passes():
    low, high = wilson_interval(0, 10)
    assert low == pytest.approx(0.0, abs=1e-9)
    assert 0.2 < high < 0.4


def test_wilson_interval_contains_the_rate():
    low, high = wilson_interval(5, 10)
    assert low < 0.5 < high


def test_more_attempts_give_a_narrower_interval():
    low_small, high_small = wilson_interval(5, 10)
    low_big, high_big = wilson_interval(50, 100)
    assert (high_big - low_big) < (high_small - low_small)


def test_wilson_interval_rejects_bad_input():
    with pytest.raises(ValueError):
        wilson_interval(1, 0)
    with pytest.raises(ValueError):
        wilson_interval(11, 10)


@pytest.mark.parametrize(
    "rate, expected",
    [
        (0.0, "too_hard"),
        (0.05, "too_hard"),
        (0.1, "in_range"),
        (0.3, "in_range"),
        (0.31, "too_easy"),
        (1.0, "too_easy"),
    ],
)
def test_classify(rate, expected):
    assert classify(rate) == expected


def test_always_correct_solver_is_too_easy():
    result = calibrate(make_task(), make_solver([True]), attempts=10)
    assert result.passes == 10
    assert result.solve_rate == 1.0
    assert result.verdict == "too_easy"


def test_always_wrong_solver_is_too_hard():
    result = calibrate(make_task(), make_solver([False]), attempts=10)
    assert result.passes == 0
    assert result.solve_rate == 0.0
    assert result.verdict == "too_hard"


def test_sometimes_correct_solver_is_in_range():
    pattern = [True, True] + [False] * 8  # right 2 times out of 10
    result = calibrate(make_task(), make_solver(pattern), attempts=10)
    assert result.passes == 2
    assert result.solve_rate == pytest.approx(0.2)
    assert result.verdict == "in_range"
    assert result.ci_low < 0.2 < result.ci_high


def test_broken_golden_solution_is_rejected():
    task = make_task(golden_solution=WRONG_SOLUTION)
    with pytest.raises(ValueError):
        calibrate(task, make_solver([True]), attempts=3)


def test_attempts_must_be_positive():
    with pytest.raises(ValueError):
        calibrate(make_task(), make_solver([True]), attempts=0)


def test_timeouts_are_counted():
    def looping_solver(task):
        return LOOP_SOLUTION

    result = calibrate(make_task(), looping_solver, attempts=1, timeout=2)
    assert result.passes == 0
    assert result.timeouts == 1
    assert result.verdict == "too_hard"
