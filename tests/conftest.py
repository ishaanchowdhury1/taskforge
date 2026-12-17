import json

import pytest

GOOD_SOLUTION = "def reverse(s):\n    return s[::-1]\n"

TESTS = (
    "from solution import reverse\n\n\n"
    "def test_basic():\n    assert reverse('abc') == 'cba'\n"
)


@pytest.fixture
def make_task_folder(tmp_path):
    """Create a task folder inside a temporary directory and return its path."""

    def make(
        name="reverse-string",
        solution=GOOD_SOLUTION,
        title="Reverse a string",
        skip=(),
    ):
        folder = tmp_path / name
        folder.mkdir()
        files = {
            "task.json": json.dumps({"title": title, "tags": ["strings"]}),
            "prompt.md": "Write a function reverse(s) that returns the string s reversed.\n",
            "solution.py": solution,
            "test_solution.py": TESTS,
        }
        for filename, content in files.items():
            if filename not in skip:
                (folder / filename).write_text(content, encoding="utf-8")
        return folder

    return make
