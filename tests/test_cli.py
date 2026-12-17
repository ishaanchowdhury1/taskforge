from taskforge.cli import main

WRONG_SOLUTION = "def reverse(s):\n    return s\n"


def test_verify_passes_for_good_task(make_task_folder, capsys):
    folder = make_task_folder()
    assert main(["verify", str(folder)]) == 0
    output = capsys.readouterr().out
    assert "PASS" in output
    assert "reverse-string" in output


def test_verify_fails_when_golden_solution_is_wrong(make_task_folder, capsys):
    folder = make_task_folder(solution=WRONG_SOLUTION)
    assert main(["verify", str(folder)]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_verify_reports_invalid_task(make_task_folder, capsys):
    folder = make_task_folder(skip=("prompt.md",))
    assert main(["verify", str(folder)]) == 1
    assert "INVALID" in capsys.readouterr().out


def test_verify_a_folder_of_tasks(make_task_folder, tmp_path, capsys):
    make_task_folder(name="good-task")
    make_task_folder(name="bad-task", solution=WRONG_SOLUTION)
    assert main(["verify", str(tmp_path)]) == 1
    assert "2 task(s), 1 failed" in capsys.readouterr().out


def test_verify_with_no_tasks_is_an_error(tmp_path):
    assert main(["verify", str(tmp_path)]) == 2
