from solution import merge_intervals


def test_empty_input():
    assert merge_intervals([]) == []


def test_single_interval():
    assert merge_intervals([[5, 5]]) == [[5, 5]]


def test_basic_merge():
    data = [[1, 3], [2, 6], [8, 10], [15, 18]]
    assert merge_intervals(data) == [[1, 6], [8, 10], [15, 18]]


def test_touching_intervals_merge():
    assert merge_intervals([[1, 4], [4, 5]]) == [[1, 5]]


def test_unsorted_input():
    assert merge_intervals([[8, 10], [1, 3], [2, 6]]) == [[1, 6], [8, 10]]


def test_interval_inside_another():
    assert merge_intervals([[1, 10], [2, 3]]) == [[1, 10]]


def test_duplicate_intervals():
    assert merge_intervals([[1, 2], [1, 2]]) == [[1, 2]]


def test_negative_numbers():
    assert merge_intervals([[-5, -1], [-3, 2]]) == [[-5, 2]]


def test_input_is_not_modified():
    data = [[3, 4], [1, 2], [2, 3]]
    copy = [list(pair) for pair in data]
    merge_intervals(data)
    assert data == copy
