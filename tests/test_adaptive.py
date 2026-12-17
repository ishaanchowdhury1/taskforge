import pytest

from taskforge.calibrate import calibrate
from taskforge.cli import main
from taskforge.schema import Task

GOOD_SOLUTION = "def reverse(s):\n    return s[::-1]\n"
WRONG_SOLUTION = "def reverse(s):\n    return s\n"
GOOD_REPLY = "```python\ndef reverse(s):\n    return s[::-1]\n```"
WRONG_REPLY = "```python\ndef reverse(s):\n    return s\n```"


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


def counting_solver(pattern):
    calls = {"n": 0}

    def solver(task):
        index = calls["n"]
        calls["n"] += 1
        return GOOD_SOLUTION if pattern[index % len(pattern)] else WRONG_SOLUTION

    solver.calls = calls
    return solver


def test_without_max_attempts_it_runs_exactly_attempts():
    solver = counting_solver([True])
    result = calibrate(make_task(), solver, attempts=5)
    assert result.attempts == 5
    assert solver.calls["n"] == 5


def test_a_clear_result_stops_at_the_minimum():
    solver = counting_solver([True])
    result = calibrate(make_task(), solver, attempts=10, max_attempts=40)
    assert result.attempts == 10
    assert result.confident
    assert solver.calls["n"] == 10


def test_an_unsure_result_keeps_going_until_the_maximum():
    solver = counting_solver([True] + [False] * 9)  # 10% forever
    result = calibrate(make_task(), solver, attempts=10, max_attempts=25)
    assert result.attempts == 25
    assert result.passes == 3
    assert result.solve_rate == pytest.approx(3 / 25)
    assert solver.calls["n"] == 25


def test_an_unsure_result_can_become_confident_and_stop():
    # 4 wrong answers, then always right: starts unsure, ends clearly easy.
    solver = counting_solver([False] * 4 + [True] * 100)
    result = calibrate(make_task(), solver, attempts=5, max_attempts=100)
    assert result.confident
    assert result.verdict == "too_easy"
    assert 5 < result.attempts < 100


def test_attempt_hook_numbers_follow_on():
    seen = []
    solver = counting_solver([True] + [False] * 9)
    calibrate(
        make_task(),
        solver,
        attempts=2,
        max_attempts=4,
        on_attempt=lambda index, code, run: seen.append(index),
    )
    assert seen == [1, 2, 3, 4]


def test_max_attempts_below_attempts_is_rejected():
    with pytest.raises(ValueError, match="max_attempts"):
        calibrate(make_task(), counting_solver([True]), attempts=5, max_attempts=3)


def test_cli_stops_early_for_a_clear_task(make_task_folder, fake_server, capsys):
    server = fake_server([GOOD_REPLY] * 20)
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
            "5",
            "--max-attempts",
            "20",
        ]
    )
    output = capsys.readouterr().out
    assert code == 0
    assert "attempts per task: 5-20" in output
    assert "5/5" in output
    assert len(server.requests) == 5


def test_cli_continues_for_an_unsure_task(make_task_folder, fake_server, capsys):
    server = fake_server([GOOD_REPLY] + [WRONG_REPLY] * 9)
    folder = make_task_folder()
    main(
        [
            "calibrate",
            str(folder),
            "--model",
            "m",
            "--base-url",
            server.base_url,
            "--attempts",
            "3",
            "--max-attempts",
            "6",
        ]
    )
    assert len(server.requests) == 6
    assert "/6 = " in capsys.readouterr().out


def test_cli_rejects_max_attempts_below_attempts(make_task_folder, capsys):
    folder = make_task_folder()
    code = main(
        ["calibrate", str(folder), "--model", "m", "--attempts", "5", "--max-attempts", "2"]
    )
    assert code == 2
    assert "--max-attempts must be at least --attempts" in capsys.readouterr().out
