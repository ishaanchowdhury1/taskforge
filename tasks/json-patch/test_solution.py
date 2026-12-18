import copy

import pytest

from solution import apply_patch


def test_add_dict_key_and_overwrite():
    doc = {"a": 1}
    res = apply_patch(
        doc,
        [
            {"op": "add", "path": "/b", "value": 2},
            {"op": "add", "path": "/a", "value": 99},
        ],
    )
    assert res == {"a": 99, "b": 2}
    assert doc == {"a": 1}


def test_add_to_list_index_and_dash_append():
    doc = {"items": ["a", "c"]}
    res = apply_patch(
        doc,
        [
            {"op": "add", "path": "/items/1", "value": "b"},
            {"op": "add", "path": "/items/-", "value": "d"},
            {"op": "add", "path": "/items/4", "value": "e"},
        ],
    )
    assert res == {"items": ["a", "b", "c", "d", "e"]}


def test_add_and_replace_root_document():
    assert apply_patch({"x": 1}, [{"op": "add", "path": "", "value": [1, 2]}]) == [1, 2]
    assert apply_patch({"x": 1}, [{"op": "replace", "path": "", "value": "ok"}]) == "ok"


def test_remove_dict_and_list_elements():
    doc = {"a": 1, "b": [10, 20, 30]}
    res = apply_patch(
        doc,
        [
            {"op": "remove", "path": "/a"},
            {"op": "remove", "path": "/b/1"},
        ],
    )
    assert res == {"b": [10, 30]}


def test_replace_existing_values():
    doc = {"a": {"x": 1}, "b": [1, 2]}
    res = apply_patch(
        doc,
        [
            {"op": "replace", "path": "/a/x", "value": 2},
            {"op": "replace", "path": "/b/0", "value": 9},
        ],
    )
    assert res == {"a": {"x": 2}, "b": [9, 2]}


def test_pointer_escaping_order():
    doc = {"a/b": 1, "m~n": 2, "~1": 3, "/": 4}
    res = apply_patch(
        doc,
        [
            {"op": "replace", "path": "/a~1b", "value": 10},
            {"op": "replace", "path": "/m~0n", "value": 20},
            {"op": "replace", "path": "/~01", "value": 30},
            {"op": "test", "path": "/~1", "value": 4},
        ],
    )
    assert res == {"a/b": 10, "m~n": 20, "~1": 30, "/": 4}


def test_move_and_self_move():
    doc = {"a": {"x": 1}, "b": [1, 2, 3]}
    res = apply_patch(
        doc,
        [
            {"op": "move", "from": "/a/x", "path": "/b/1"},
            {"op": "move", "from": "/b", "path": "/b"},
        ],
    )
    assert res == {"a": {}, "b": [1, 1, 2, 3]}


def test_move_into_descendant_raises():
    with pytest.raises(ValueError):
        apply_patch({"a": {"b": {}}}, [{"op": "move", "from": "/a", "path": "/a/b/c"}])


def test_copy_creates_independent_deep_copy():
    doc = {"src": {"nested": [1, 2]}}
    res = apply_patch(
        doc,
        [
            {"op": "copy", "from": "/src", "path": "/dst"},
            {"op": "add", "path": "/dst/nested/-", "value": 3},
        ],
    )
    assert res == {"src": {"nested": [1, 2]}, "dst": {"nested": [1, 2, 3]}}


def test_test_strict_json_equality():
    doc = {"flag": True, "zero": 0, "num": 1, "nested": [{"k": 2.0}]}
    res = apply_patch(
        doc,
        [
            {"op": "test", "path": "/flag", "value": True},
            {"op": "test", "path": "/num", "value": 1.0},
            {"op": "test", "path": "/nested", "value": [{"k": 2}]},
        ],
    )
    assert res == doc

    with pytest.raises(ValueError):
        apply_patch(doc, [{"op": "test", "path": "/flag", "value": 1}])
    with pytest.raises(ValueError):
        apply_patch(doc, [{"op": "test", "path": "/zero", "value": False}])
    with pytest.raises(ValueError):
        apply_patch(doc, [{"op": "test", "path": "/nested", "value": [{"k": 3}]}])


def test_failure_does_not_mutate_input_document():
    doc = {"a": [1, 2]}
    snapshot = copy.deepcopy(doc)
    with pytest.raises(ValueError):
        apply_patch(
            doc,
            [
                {"op": "add", "path": "/a/-", "value": 3},
                {"op": "remove", "path": "/missing"},
            ],
        )
    assert doc == snapshot


@pytest.mark.parametrize(
    "bad_ops",
    [
        "not-a-list",
        [{"op": "add", "path": "no-slash", "value": 1}],
        [{"op": "add", "path": "/~2", "value": 1}],
        [{"op": "add", "path": "/~", "value": 1}],
        [{"op": "add", "path": "/items/01", "value": 1}],
        [{"op": "add", "path": "/items/5", "value": 1}],
        [{"op": "remove", "path": "/items/-"}],
        [{"op": "remove", "path": ""}],
        [{"op": "replace", "path": "/missing", "value": 1}],
        [{"op": "replace", "path": "/items/2", "value": 1}],
        [{"op": "add", "path": "/missing/child", "value": 1}],
        [{"op": "add", "path": "/scalar/child", "value": 1}],
        [{"op": "add", "path": "/x"}],
        [{"op": "move", "path": "/x"}],
        [{"op": "copy", "from": "/missing", "path": "/x"}],
        [{"op": "unknown", "path": "/x"}],
    ],
)
def test_invalid_operations_raise(bad_ops):
    doc = {"items": ["a", "b"], "scalar": 42}
    with pytest.raises(ValueError):
        apply_patch(doc, bad_ops)
