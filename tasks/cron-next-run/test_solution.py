from datetime import datetime

import pytest

from solution import next_run


def test_every_minute():
    assert next_run("* * * * *", datetime(2024, 1, 1, 0, 0)) == datetime(2024, 1, 1, 0, 1)


def test_result_is_strictly_after():
    after = datetime(2024, 1, 1, 10, 30)
    assert next_run("30 10 * * *", after) == datetime(2024, 1, 2, 10, 30)


def test_seconds_in_after_are_respected():
    expression = "30 10 * * *"
    assert next_run(expression, datetime(2024, 1, 1, 10, 29, 45)) == datetime(2024, 1, 1, 10, 30)
    assert next_run(expression, datetime(2024, 1, 1, 10, 30, 15)) == datetime(2024, 1, 2, 10, 30)
    assert next_run(expression, datetime(2024, 1, 1, 10, 30, 0, 1)) == datetime(2024, 1, 2, 10, 30)


def test_result_has_no_seconds():
    result = next_run("* * * * *", datetime(2024, 1, 1, 0, 0, 30, 500))
    assert result == datetime(2024, 1, 1, 0, 1)
    assert result.second == 0 and result.microsecond == 0


def test_step_values():
    assert next_run("*/15 * * * *", datetime(2024, 1, 1, 12, 7)) == datetime(2024, 1, 1, 12, 15)
    assert next_run("*/15 * * * *", datetime(2024, 1, 1, 12, 45)) == datetime(2024, 1, 1, 13, 0)
    assert next_run("*/1 * * * *", datetime(2024, 1, 1, 12, 0)) == datetime(2024, 1, 1, 12, 1)
    assert next_run("*/2 * * * *", datetime(2024, 1, 1, 12, 1)) == datetime(2024, 1, 1, 12, 2)
    assert next_run("0 */12 * * *", datetime(2024, 1, 1, 13, 0)) == datetime(2024, 1, 2, 0, 0)


def test_range_with_step():
    assert next_run("10-40/10 * * * *", datetime(2024, 1, 1, 12, 41)) == datetime(2024, 1, 1, 13, 10)
    assert next_run("10-40/10 * * * *", datetime(2024, 1, 1, 12, 25)) == datetime(2024, 1, 1, 12, 30)
    assert next_run("1-5/1 * * * *", datetime(2024, 1, 1, 12, 3)) == datetime(2024, 1, 1, 12, 4)
    assert next_run("1-5/2 * * * *", datetime(2024, 1, 1, 12, 3)) == datetime(2024, 1, 1, 12, 5)


def test_single_value_range():
    assert next_run("5-5 10-10 * * *", datetime(2024, 1, 1, 10, 0)) == datetime(2024, 1, 1, 10, 5)
    assert next_run("5-5/2 10-10/1 * * *", datetime(2024, 1, 1, 10, 5)) == datetime(2024, 1, 2, 10, 5)


def test_highest_allowed_values():
    assert next_run("59 23 31 12 6", datetime(2024, 12, 30, 0, 0)) == datetime(2024, 12, 31, 23, 59)


def test_lists_and_ranges():
    expression = "0,30 9-17 * * *"
    assert next_run(expression, datetime(2024, 1, 1, 17, 30)) == datetime(2024, 1, 2, 9, 0)
    assert next_run(expression, datetime(2024, 1, 1, 9, 0)) == datetime(2024, 1, 1, 9, 30)


def test_month_rollover():
    assert next_run("0 0 1 * *", datetime(2024, 1, 15)) == datetime(2024, 2, 1)


def test_year_rollover():
    assert next_run("0 0 1 1 *", datetime(2024, 6, 1)) == datetime(2025, 1, 1)


def test_leap_day():
    assert next_run("0 0 29 2 *", datetime(2023, 3, 1)) == datetime(2024, 2, 29)
    assert next_run("0 0 29 2 *", datetime(2024, 2, 29)) == datetime(2028, 2, 29)


def test_leap_day_across_a_non_leap_century():
    assert next_run("0 0 29 2 *", datetime(2096, 3, 1)) == datetime(2104, 2, 29)


def test_months_without_day_31_are_skipped():
    assert next_run("0 0 31 * *", datetime(2024, 1, 31)) == datetime(2024, 3, 31)


def test_day_of_month_step_starts_at_one():
    assert next_run("0 0 */10 * *", datetime(2024, 1, 22)) == datetime(2024, 1, 31)
    assert next_run("0 0 */10 * *", datetime(2024, 2, 1)) == datetime(2024, 2, 11)
    assert next_run("0 0 */10 * *", datetime(2024, 2, 22)) == datetime(2024, 3, 1)


def test_day_of_week_monday():
    assert next_run("0 9 * * 1", datetime(2024, 1, 1, 9, 0)) == datetime(2024, 1, 8, 9, 0)
    assert next_run("0 9 * * 1", datetime(2024, 1, 1, 8, 0)) == datetime(2024, 1, 1, 9, 0)


def test_sunday_is_zero_and_saturday_is_six():
    assert next_run("0 0 * * 0", datetime(2024, 1, 1)) == datetime(2024, 1, 7)
    assert next_run("0 0 * * 6", datetime(2024, 1, 1)) == datetime(2024, 1, 6)


def test_day_of_week_range():
    assert next_run("0 12 * * 1-5", datetime(2024, 1, 5, 12, 0)) == datetime(2024, 1, 8, 12, 0)


def test_day_of_month_or_day_of_week_when_both_are_restricted():
    # "the 13th, or any Friday"
    assert next_run("0 0 13 * 5", datetime(2024, 9, 1)) == datetime(2024, 9, 6)
    assert next_run("0 0 13 * 5", datetime(2024, 9, 7)) == datetime(2024, 9, 13)
    assert next_run("0 0 13 * 5", datetime(2024, 9, 13)) == datetime(2024, 9, 20)
    assert next_run("0 0 13 * 5", datetime(2024, 9, 14)) == datetime(2024, 9, 20)


def test_star_with_step_counts_as_restricted():
    # day-of-month "*/2" is restricted, so Mondays also match
    assert next_run("0 0 */2 * 1", datetime(2024, 1, 1)) == datetime(2024, 1, 3)
    assert next_run("0 0 */2 * 1", datetime(2024, 1, 3)) == datetime(2024, 1, 5)
    assert next_run("0 0 */2 * 1", datetime(2024, 1, 5)) == datetime(2024, 1, 7)
    assert next_run("0 0 */2 * 1", datetime(2024, 1, 7)) == datetime(2024, 1, 8)


def test_month_restriction():
    assert next_run("0 0 * 3 *", datetime(2024, 1, 1)) == datetime(2024, 3, 1)
    assert next_run("0 0 * 3 *", datetime(2024, 3, 31, 0, 0)) == datetime(2025, 3, 1)


@pytest.mark.parametrize(
    "expression",
    [
        "",
        "* * * *",
        "* * * * * *",
        "*  * * * *",
        " * * * * *",
        "60 * * * *",
        "* 24 * * *",
        "0 0,24 * * *",
        "* * 0 * *",
        "* * 32 * *",
        "0 0 1,32 * *",
        "* * * 0 *",
        "* * * 13 *",
        "0 0 * 1,13 *",
        "* * * * 7",
        "0 0 * * 0,7",
        "*/0 * * * *",
        "\u0662 * * * *",
        "*/\u0662 * * * *",
        "5-1 * * * *",
        "a * * * *",
        "-5 * * * *",
        "1,,2 * * * *",
        "1- * * * *",
        "*/ * * * *",
        "5/10 * * * *",
        "1-2-3 * * * *",
    ],
)
def test_invalid_expressions(expression):
    with pytest.raises(ValueError):
        next_run(expression, datetime(2024, 1, 1))


def test_ten_year_boundary():
    # Eight-year gap across 2100 is within the 10-year limit.
    assert next_run("0 0 29 2 *", datetime(2096, 2, 29, 0, 0)) == datetime(2104, 2, 29, 0, 0)


def test_impossible_schedules_raise():
    with pytest.raises(ValueError):
        next_run("0 0 30 2 *", datetime(2024, 1, 1))
    with pytest.raises(ValueError):
        next_run("0 0 31 4 *", datetime(2024, 1, 1))
