import pytest

from solution import evaluate_sheet


def test_empty_sheet():
    assert evaluate_sheet({}) == {}


def test_integers_and_plain_numeric_strings():
    result = evaluate_sheet({"A1": 10, "B1": " -5 ", "C1": "+12", "D1": 0})
    assert result == {"A1": 10, "B1": -5, "C1": 12, "D1": 0}


def test_operator_precedence_and_parentheses():
    result = evaluate_sheet(
        {
            "A1": "=2 + 3 * 4",
            "A2": "=(2 + 3) * 4",
            "A3": "=20 - 5 - 3",
            "A4": "=20 // 3 // 2",
        }
    )
    assert result == {"A1": 14, "A2": 20, "A3": 12, "A4": 3}


def test_unary_plus_and_minus():
    result = evaluate_sheet(
        {
            "A1": 5,
            "A2": "=-A1",
            "A3": "=--A1",
            "A4": "=+A1 + -(2 + 3)",
        }
    )
    assert result == {"A1": 5, "A2": -5, "A3": 5, "A4": 0}


def test_floor_division_with_negatives():
    result = evaluate_sheet({"A1": "=-7 // 2", "A2": "=7 // -2"})
    assert result == {"A1": -4, "A2": -4}


def test_cell_references_and_dependency_chains():
    result = evaluate_sheet(
        {
            "C1": "=A1 + B1 * 2",
            "B1": "=A1 + 3",
            "A1": 4,
        }
    )
    assert result == {"C1": 18, "B1": 7, "A1": 4}


def test_multi_letter_columns_across_z_boundary():
    result = evaluate_sheet(
        {
            "Z1": 10,
            "AA1": 20,
            "AB1": 30,
            "AC1": "=SUM(Z1:AB1)",
            "AD1": "=AVG(Z1:AB1)",
        }
    )
    assert result["AC1"] == 60
    assert result["AD1"] == 20


def test_sum_and_avg_with_reverse_range_and_missing_cells():
    # Rectangle B2:A1 covers A1, A2, B1, B2 (4 cells). B1 and A2 are missing -> 0.
    result = evaluate_sheet(
        {
            "A1": 10,
            "B2": 6,
            "C1": "=SUM(B2:A1)",
            "C2": "=AVG(B2:A1)",
            "C3": "=SUM(A1, B2, 4)",
            "C4": "=AVG(-5, 0)",
        }
    )
    assert result["C1"] == 16
    assert result["C2"] == 4
    assert result["C3"] == 20
    assert result["C4"] == -3


def test_nested_functions_and_expressions():
    result = evaluate_sheet(
        {
            "A1": 2,
            "A2": 4,
            "B1": "=SUM(A1:A2, AVG(10, 20)) * 2",
        }
    )
    assert result["B1"] == 42


def test_direct_and_indirect_cycles_raise():
    with pytest.raises(ValueError):
        evaluate_sheet({"A1": "=A1 + 1"})
    with pytest.raises(ValueError):
        evaluate_sheet({"A1": "=B1", "B1": "=C1", "C1": "=A1"})


def test_cycle_through_range_raises():
    with pytest.raises(ValueError):
        evaluate_sheet({"A1": 1, "B1": "=SUM(A1:C1)", "C1": "=B1"})


def test_missing_standalone_cell_reference_raises():
    with pytest.raises(ValueError):
        evaluate_sheet({"A1": "=B1 + 1"})


def test_division_by_zero_raises():
    with pytest.raises(ValueError):
        evaluate_sheet({"A1": "=10 // (2 - 2)"})


@pytest.mark.parametrize("bad_key", ["a1", "A0", "A01", "1A", "A", "1", ""])
def test_invalid_cell_names_raise(bad_key):
    with pytest.raises(ValueError):
        evaluate_sheet({bad_key: 1})


@pytest.mark.parametrize(
    "bad_value",
    [
        True,
        False,
        1.5,
        None,
        "",
        "=",
        "=   ",
        "=1 / 2",
        "=SUM()",
        "=SUM(A1",
        "=MIN(1, 2)",
        "=A1:B2",
        "=SUM(A1 : B2)",
        "=1 +",
        "=(1 + 2",
        "=(1 + 2,",
        "=1 + 2)",
        "=A0",
        "=\u0661",
        "\u0661",
        "+",
        "abc",
    ],
)
def test_invalid_values_and_formulas_raise(bad_value):
    with pytest.raises(ValueError):
        evaluate_sheet({"A1": bad_value, "B2": 1})
