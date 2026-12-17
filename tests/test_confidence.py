import pytest

from taskforge.calibrate import calibrate, is_confident, wilson_interval
from taskforge.cli import format_result, main
from taskforge.schema import Task

GOOD_SOLUTION = "def reverse(s):\n    return s[::-1]\n"
WRONG_SOLUTION = "def reverse(s):\n    return s\n"
GOOD_REPLY = "```python\ndef reverse(s):\n    return s[::-1]\n```"


def make_task():
    return Task(
        id="reverse-string",
        title="Reverse a string",
        prompt="Write a function reverse(s) that returns the string s reversed.",
        golden_solution=GOOD_SOLUTION,
        tests=(
            "from solution import reverse\n\n\n"
            "def test_basic():\n    assert reverse('abc') == 'cba'\n"
        ),
    )


def test_interval_entirely_above_the_band_is_confident():
    assert is_confident(0.72, 1.0)


def test_interval_entirely_below_the_band_is_confident():
    assert is_confident(0.0, 0.05)


def test_interval_entirely_inside_the_band_is_confident():
    assert is_confident(0.12, 0.28)


def test_interval_crossing_an_edge_is_not_confident():
    assert not is_confident(0.02, 0.40)
    assert not is_confident(0.24, 0.76)
    assert not is_confident(0.0, 0.28)


@pytest.mark.parametrize(
    "passes, attempts, expected",
    [(10, 10, True), (7, 10, True), (5, 10, False), (1, 10, False), (0, 10, False), (0, 100, True)],
)
def test_confidence_from_real_counts(passes, attempts, expected):
    low, high = wilson_interval(passes, attempts)
    assert is_confident(low, high) is expected


def test_calibrate_marks_a_clear_result_as_confident():
    result = calibrate(make_task(), lambda task: GOOD_SOLUTION, attempts=10)
    assert result.verdict == "too_easy"
    assert result.confident


def test_calibrate_marks_a_small_sample_as_not_confident():
    calls = {"n": 0}

    def solver(task):
        calls["n"] += 1
        return GOOD_SOLUTION if calls["n"] == 1 else WRONG_SOLUTION

    result = calibrate(make_task(), solver, attempts=10)
    assert result.passes == 1
    assert result.verdict == "in_range"
    assert not result.confident
    assert "not sure yet" in format_result(result)


def test_clear_result_has_no_warning_text():
    result = calibrate(make_task(), lambda task: GOOD_SOLUTION, attempts=10)
    assert "not sure yet" not in format_result(result)


def test_summary_counts_the_unsure_tasks(make_task_folder, fake_server, capsys):
    server = fake_server([GOOD_REPLY, "```python\nx = 1\n```", "```python\nx = 1\n```"])
    folder = make_task_folder()
    code = main(
        [
            "calibrate",
            str(folder),
            "--model",
            "m",
            "--base-url",
            server.base_url,
            "--attempts",
            "3",
        ]
    )
    output = capsys.readouterr().out
    assert code == 0
    assert "not sure yet" in output
    assert "(1 not sure yet)" in output
