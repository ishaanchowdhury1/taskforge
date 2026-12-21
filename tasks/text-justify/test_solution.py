import pytest

from solution import justify


def test_empty_words_returns_empty():
    assert justify([], 10) == []
    assert justify([], 1) == []


def test_classic_paragraph_with_left_biased_spaces():
    words = ["This", "is", "an", "example", "of", "text", "justification."]
    assert justify(words, 16) == [
        "This    is    an",
        "example  of text",
        "justification.  ",
    ]


def test_uneven_spaces_distributed_left_to_right():
    words = ["What", "must", "be", "shall", "be."]
    assert justify(words, 12) == [
        "What must be",
        "shall be.   ",
    ]

    words2 = ["a", "bb", "cc", "dddddddddd"]
    # Line 1: "a" (1) + "bb" (2) + "cc" (2) = 5 letters, 7 spaces across 2 gaps -> 4 and 3.
    assert justify(words2, 12) == [
        "a    bb   cc",
        "dddddddddd  ",
    ]


def test_exact_fit_line_and_width_one():
    assert justify(["ab", "cd"], 5) == ["ab cd"]
    assert justify(["a", "b", "c"], 1) == ["a", "b", "c"]


def test_single_word_non_last_line_is_left_justified():
    words = ["a", "verylongword", "b"]
    assert justify(words, 12) == [
        "a           ",
        "verylongword",
        "b           ",
    ]


def test_last_line_multi_word_is_left_justified():
    words = ["Science", "is", "what", "we", "understand", "well", "enough", "to", "explain"]
    assert justify(words, 20) == [
        "Science  is  what we",
        "understand      well",
        "enough to explain   ",
    ]


def test_width_equal_to_max_word_length():
    assert justify(["hello"], 5) == ["hello"]
    assert justify(["abc", "defg"], 4) == ["abc ", "defg"]


def test_input_does_not_mutate_words_list():
    words = ["alpha", "beta", "gamma"]
    snapshot = list(words)
    _ = justify(words, 11)
    assert words == snapshot


@pytest.mark.parametrize("bad_width", [0, -1, -10, True, False, 10.5, "10", None])
def test_invalid_width_raises(bad_width):
    with pytest.raises(ValueError):
        justify(["a"], bad_width)


def test_empty_words_still_validates_width():
    with pytest.raises(ValueError):
        justify([], 0)
    with pytest.raises(ValueError):
        justify([], True)


@pytest.mark.parametrize("bad_words", [("a", "b"), "abc", None, 123])
def test_non_list_words_raises(bad_words):
    with pytest.raises(ValueError):
        justify(bad_words, 10)


@pytest.mark.parametrize(
    "bad_element",
    ["", "hello world", "a\tb", "a\nb", " leading", "trailing ", " ", 123, None],
)
def test_invalid_word_element_raises(bad_element):
    with pytest.raises(ValueError):
        justify(["ok", bad_element], 20)


def test_word_longer_than_width_raises():
    with pytest.raises(ValueError):
        justify(["short", "toolongword"], 8)
    with pytest.raises(ValueError):
        justify(["ab"], 1)
