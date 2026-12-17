import pytest

from taskforge.loader import TaskLoadError, find_task_folders, load_task


def test_load_task(make_task_folder):
    task = load_task(make_task_folder())
    assert task.id == "reverse-string"
    assert task.title == "Reverse a string"
    assert task.tags == ["strings"]
    assert task.prompt.startswith("Write a function reverse")
    assert "def reverse" in task.golden_solution
    assert "def test_basic" in task.tests


def test_missing_file_is_reported(make_task_folder):
    folder = make_task_folder(skip=("prompt.md",))
    with pytest.raises(TaskLoadError, match="prompt.md"):
        load_task(folder)


def test_bad_json_is_reported(make_task_folder):
    folder = make_task_folder()
    (folder / "task.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(TaskLoadError, match="not valid JSON"):
        load_task(folder)


def test_invalid_task_is_reported(make_task_folder):
    folder = make_task_folder(name="Bad Name")
    with pytest.raises(TaskLoadError):
        load_task(folder)


def test_not_a_folder(tmp_path):
    with pytest.raises(TaskLoadError):
        load_task(tmp_path / "does-not-exist")


def test_find_single_task_folder(make_task_folder):
    folder = make_task_folder()
    assert find_task_folders(folder) == [folder]


def test_find_all_task_folders_sorted(make_task_folder, tmp_path):
    make_task_folder(name="beta-task")
    make_task_folder(name="alpha-task")
    (tmp_path / "not-a-task").mkdir()
    names = [folder.name for folder in find_task_folders(tmp_path)]
    assert names == ["alpha-task", "beta-task"]


def test_find_in_missing_path_fails(tmp_path):
    with pytest.raises(TaskLoadError):
        find_task_folders(tmp_path / "does-not-exist")
