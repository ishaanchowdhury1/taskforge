import pytest

from solution import latest_matching, matches


def test_exact_and_bare_equality():
    assert matches("1.2.3", "1.2.3") is True
    assert matches("1.2.3", "=1.2.3") is True
    assert matches("1.2.4", "1.2.3") is False


def test_comparison_operators():
    assert matches("1.2.3", ">=1.2.3 <2.0.0 !=1.5.0") is True
    assert matches("1.5.0", ">=1.2.3 <2.0.0 !=1.5.0") is False
    assert matches("2.0.0", "<=2.0.0 >1.9.9") is True
    assert matches("1.9.9", ">1.9.9") is False
    assert matches("1.2.3", "<=1.2.2") is False


def test_build_metadata_ignored_in_comparison():
    assert matches("1.2.3+build.42", "=1.2.3+other") is True
    assert matches("1.2.3+20130313", ">=1.2.3") is True


def test_prerelease_precedence_and_numeric_vs_alpha():
    assert matches("1.0.0-alpha.2", ">1.0.0-alpha.1 <=1.0.0-alpha.10") is True
    assert matches("1.0.0-alpha.10", ">1.0.0-alpha.2 <=1.0.0-alpha.10") is True
    assert matches("1.0.0-alpha", ">1.0.0-1 <=1.0.0-alpha") is True
    assert matches("1.0.0-alpha.1", ">1.0.0-alpha <=1.0.0-alpha.1") is True
    assert matches("1.0.0-1", "<1.0.0-alpha >=1.0.0-1") is True


def test_normal_release_beats_prerelease():
    assert matches("1.0.0", ">1.0.0-rc.1") is True
    assert matches("1.0.0", "<1.0.0-rc.1") is False
    assert matches("1.0.0-rc.1", ">=1.0.0-rc.1 <1.0.0") is True


def test_prerelease_opt_in_rule():
    assert matches("1.2.3-alpha", ">=1.0.0 <2.0.0") is False
    assert matches("1.2.3-alpha", "!=1.2.3-beta >=1.2.3-alpha") is True
    assert matches("1.2.3-alpha", "!=1.2.3-beta") is False
    assert matches("1.2.4-alpha", ">=1.2.3-alpha <2.0.0") is False


def test_tilde_range_behavior():
    assert matches("1.2.3", "~1.2.3") is True
    assert matches("1.2.9", "~1.2.3") is True
    assert matches("1.3.0", "~1.2.3") is False
    assert matches("0.2.5", "~0.2.3") is True
    assert matches("0.3.0", "~0.2.3") is False


def test_caret_range_major_minor_patch():
    assert matches("1.2.3", "^1.2.3") is True
    assert matches("1.9.0", "^1.2.3") is True
    assert matches("2.0.0", "^1.2.3") is False
    assert matches("0.2.3", "^0.2.3") is True
    assert matches("0.2.9", "^0.2.3") is True
    assert matches("0.3.0", "^0.2.3") is False
    assert matches("0.0.3", "^0.0.3") is True
    assert matches("0.0.4", "^0.0.3") is False


def test_latest_matching_picks_highest_and_preserves_first_build_tie():
    versions = ["1.0.0", "1.2.0+b1", "1.2.0+b2", "2.0.0"]
    assert latest_matching(versions, "^1.0.0") == "1.2.0+b1"


def test_latest_matching_returns_none_when_empty_or_unmatched():
    assert latest_matching([], "^1.0.0") is None
    assert latest_matching(["1.0.0", "1.1.0"], ">=2.0.0") is None


def test_latest_matching_with_prerelease_opt_in():
    versions = ["1.2.3-alpha.1", "1.2.3-alpha.2", "1.2.3-beta", "1.2.4-rc.1"]
    assert latest_matching(versions, ">=1.2.3-alpha.1 <1.3.0") == "1.2.3-beta"


def test_latest_matching_validates_all_versions():
    with pytest.raises(ValueError):
        latest_matching(["1.0.0", "bad"], ">=1.0.0")


@pytest.mark.parametrize(
    "bad_version",
    [
        "",
        "1.2",
        "1.2.3.4",
        "01.2.3",
        "1.02.3",
        "1.2.03",
        "-1.2.3",
        "\u0661.2.3",
        "1.2.3-",
        "1.2.3+",
        "1.2.3-01",
        "1.2.3-alpha..1",
        "1.2.3+build!",
    ],
)
def test_invalid_versions_raise(bad_version):
    with pytest.raises(ValueError):
        matches(bad_version, ">=0.0.0")


@pytest.mark.parametrize(
    "bad_spec",
    [
        "",
        "   ",
        ">= 1.0.0",
        "==1.0.0",
        "1.0.0\t2.0.0",
        "^bad",
    ],
)
def test_invalid_specs_raise(bad_spec):
    with pytest.raises(ValueError):
        matches("1.0.0", bad_spec)
