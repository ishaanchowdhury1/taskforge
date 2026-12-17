from pathlib import Path

import pytest

from taskforge.loader import find_task_folders, load_task
from taskforge.runner import verify_golden

TASKS_DIR = Path(__file__).resolve().parent.parent / "tasks"
TASK_FOLDERS = find_task_folders(TASKS_DIR)


def test_there_are_example_tasks():
    assert len(TASK_FOLDERS) >= 2


@pytest.mark.parametrize("folder", TASK_FOLDERS, ids=lambda folder: folder.name)
def test_golden_solution_passes_its_tests(folder):
    task = load_task(folder)
    assert verify_golden(task).passed
