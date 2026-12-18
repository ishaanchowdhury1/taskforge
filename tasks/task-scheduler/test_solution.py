import pytest

from solution import schedule_tasks


def test_empty_tasks():
    assert schedule_tasks([], []) == {"makespan": 0, "order": [], "schedule": {}}


def test_single_task():
    result = schedule_tasks([("build", 4)], [])
    assert result == {
        "makespan": 4,
        "order": ["build"],
        "schedule": {"build": (0, 4)},
    }


def test_parallel_tasks_tie_break_by_name():
    result = schedule_tasks([("zebra", 3), ("alpha", 5), ("beta", 2)], [])
    assert result["makespan"] == 5
    assert result["order"] == ["alpha", "beta", "zebra"]
    assert result["schedule"] == {
        "zebra": (0, 3),
        "alpha": (0, 5),
        "beta": (0, 2),
    }


def test_linear_chain():
    tasks = [("a", 2), ("b", 3), ("c", 4)]
    deps = [("b", "a"), ("c", "b")]
    result = schedule_tasks(tasks, deps)
    assert result["makespan"] == 9
    assert result["order"] == ["a", "b", "c"]
    assert result["schedule"] == {"a": (0, 2), "b": (2, 5), "c": (5, 9)}


def test_diamond_waits_for_slowest_prerequisite():
    tasks = [("init", 1), ("fast", 2), ("slow", 6), ("join", 3)]
    deps = [("fast", "init"), ("slow", "init"), ("join", "fast"), ("join", "slow")]
    result = schedule_tasks(tasks, deps)
    assert result["makespan"] == 10
    assert result["order"] == ["init", "fast", "slow", "join"]
    assert result["schedule"] == {
        "init": (0, 1),
        "fast": (1, 3),
        "slow": (1, 7),
        "join": (7, 10),
    }


def test_multiple_prerequisites_first_longer_than_second():
    tasks = [("p1", 10), ("p2", 3), ("child", 2)]
    deps = [("child", "p1"), ("child", "p2")]
    result = schedule_tasks(tasks, deps)
    assert result["schedule"]["child"] == (10, 12)
    assert result["makespan"] == 12


def test_duplicate_dependencies_are_ignored():
    tasks = [("a", 2), ("b", 3)]
    deps = [("b", "a"), ("b", "a")]
    result = schedule_tasks(tasks, deps)
    assert result == {
        "makespan": 5,
        "order": ["a", "b"],
        "schedule": {"a": (0, 2), "b": (2, 5)},
    }


def test_disconnected_components_with_different_start_times():
    tasks = [("a", 2), ("b", 3), ("x", 4), ("y", 1)]
    deps = [("b", "a"), ("y", "x")]
    result = schedule_tasks(tasks, deps)
    assert result["makespan"] == 5
    assert result["order"] == ["a", "x", "b", "y"]
    assert result["schedule"] == {
        "a": (0, 2),
        "b": (2, 5),
        "x": (0, 4),
        "y": (4, 5),
    }


def test_minimum_duration_one_is_accepted():
    result = schedule_tasks([("t", 1)], [])
    assert result["schedule"]["t"] == (0, 1)
    assert result["makespan"] == 1


@pytest.mark.parametrize("bad_name", ["", 123, None])
def test_invalid_task_name_raises(bad_name):
    with pytest.raises(ValueError):
        schedule_tasks([(bad_name, 1)], [])


def test_duplicate_task_name_raises():
    with pytest.raises(ValueError):
        schedule_tasks([("a", 1), ("a", 2)], [])


@pytest.mark.parametrize("bad_duration", [0, -2, 1.5, True, False, "2"])
def test_invalid_duration_raises(bad_duration):
    with pytest.raises(ValueError):
        schedule_tasks([("a", bad_duration)], [])


def test_unknown_task_in_dependency_raises():
    with pytest.raises(ValueError):
        schedule_tasks([("a", 1)], [("a", "missing")])
    with pytest.raises(ValueError):
        schedule_tasks([("a", 1)], [("missing", "a")])
    with pytest.raises(ValueError):
        schedule_tasks([], [("a", "b")])


def test_self_dependency_raises():
    with pytest.raises(ValueError):
        schedule_tasks([("a", 2)], [("a", "a")])


def test_cycle_raises():
    with pytest.raises(ValueError):
        schedule_tasks([("a", 1), ("b", 2)], [("a", "b"), ("b", "a")])
    with pytest.raises(ValueError):
        schedule_tasks(
            [("root", 1), ("x", 2), ("y", 2), ("z", 2)],
            [("x", "root"), ("y", "x"), ("z", "y"), ("x", "z")],
        )
