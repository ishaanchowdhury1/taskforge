import pytest
from pydantic import ValidationError

from taskforge.schema import Task


def make_task(**overrides):
    data = {
        "id": "reverse-string",
        "title": "Reverse a string",
        "prompt": "Write a function reverse(s) that returns the string s reversed.",
        "golden_solution": "def reverse(s):\n    return s[::-1]\n",
        "tests": (
            "from solution import reverse\n\n\n"
            "def test_basic():\n    assert reverse('abc') == 'cba'\n"
        ),
    }
    data.update(overrides)
    return Task(**data)


def test_valid_task():
    task = make_task()
    assert task.id == "reverse-string"
    assert task.language == "python"
    assert task.tags == []
    assert task.solve_rate is None


def test_bad_id_is_rejected():
    with pytest.raises(ValidationError):
        make_task(id="Bad ID!")


def test_short_prompt_is_rejected():
    with pytest.raises(ValidationError):
        make_task(prompt="too short")


def test_tests_must_contain_a_test_function():
    with pytest.raises(ValidationError):
        make_task(tests="x = 1")


def test_blank_golden_solution_is_rejected():
    with pytest.raises(ValidationError):
        make_task(golden_solution="   ")


def test_solve_rate_must_be_between_0_and_1():
    with pytest.raises(ValidationError):
        make_task(solve_rate=1.5)


def test_extra_fields_are_rejected():
    with pytest.raises(ValidationError):
        make_task(unknown_field="x")
