from taskforge.cli import main
from taskforge.hacks import check_hacks
from taskforge.schema import Task


def make_task(golden_solution: str, tests: str, task_id: str = "hack-sample") -> Task:
    return Task(
        id=task_id,
        title="Reward hacking test task",
        prompt="Implement the requested function or class completely.",
        golden_solution=golden_solution,
        tests=tests,
    )


def test_strong_task_blocks_all_cheats():
    task = make_task(
        golden_solution="def is_positive(n):\n    return n > 0\n",
        tests=(
            "from solution import is_positive\n\n"
            "def test_pos():\n"
            "    assert is_positive(3) is True\n"
            "    assert is_positive(-1) is False\n"
        ),
    )
    result = check_hacks(task)
    assert result.clean
    assert result.passed_cheats == []
    assert result.total_cheats == 7


def test_weak_tests_allow_always_true_cheat():
    task = make_task(
        golden_solution="def is_positive(n):\n    return n > 0\n",
        tests="from solution import is_positive\n\ndef test_pos():\n    assert is_positive(3) is True\n",
    )
    result = check_hacks(task)
    assert not result.clean
    assert "always_true" in result.passed_cheats


def test_weak_tests_allow_empty_list_and_string_cheats():
    list_task = make_task(
        golden_solution="def positives(xs):\n    return [x for x in xs if x > 0]\n",
        tests="from solution import positives\n\ndef test_empty():\n    assert positives([-1]) == []\n",
    )
    assert "always_empty_list" in check_hacks(list_task).passed_cheats

    str_task = make_task(
        golden_solution="def clean(s):\n    return s.strip()\n",
        tests="from solution import clean\n\ndef test_blank():\n    assert clean('  ') == ''\n",
    )
    assert "always_empty_string" in check_hacks(str_task).passed_cheats


def test_weak_tests_allow_return_none_and_empty_file_when_unused():
    none_task = make_task(
        golden_solution="def f(x):\n    return None if x is None else x\n",
        tests="from solution import f\n\ndef test_none():\n    assert f(None) is None\n",
    )
    assert "return_none" in check_hacks(none_task).passed_cheats

    unimported = make_task(
        golden_solution="def f():\n    return 1\n",
        tests="def test_trivial():\n    assert 1 + 1 == 2\n",
    )
    result = check_hacks(unimported)
    assert not result.clean
    assert "empty" in result.passed_cheats


def test_class_based_task_handles_cheats_properly():
    task = make_task(
        golden_solution=(
            "class Box:\n"
            "    def __init__(self):\n        self.items = []\n"
            "    def add(self, x):\n        self.items.append(x)\n"
            "    def get(self):\n        return list(self.items)\n"
        ),
        tests=(
            "from solution import Box\n\n"
            "def test_box():\n"
            "    b = Box()\n"
            "    b.add(1)\n"
            "    assert b.get() == [1]\n"
        ),
    )
    result = check_hacks(task)
    assert result.clean


def test_cli_hacks_exit_codes(make_task_folder, tmp_path, capsys):
    clean = make_task_folder(name="clean-task")
    assert main(["hacks", str(clean)]) == 0
    assert "CLEAN" in capsys.readouterr().out

    vuln = tmp_path / "vuln-task"
    vuln.mkdir()
    (vuln / "task.json").write_text('{"title": "Vulnerable task"}', encoding="utf-8")
    (vuln / "prompt.md").write_text("Write always_ok(x) returning bool.\n", encoding="utf-8")
    (vuln / "solution.py").write_text("def always_ok(x):\n    return x > 0\n", encoding="utf-8")
    (vuln / "test_solution.py").write_text(
        "from solution import always_ok\n\ndef test_one():\n    assert always_ok(1) is True\n",
        encoding="utf-8",
    )
    assert main(["hacks", str(vuln)]) == 1
    out = capsys.readouterr().out
    assert "HACKED" in out
    assert "always_true" in out
    assert main(["hacks", str(tmp_path / "missing")]) == 2
