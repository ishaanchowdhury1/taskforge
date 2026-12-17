from taskforge.cli import main

WRONG_SOLUTION = "def reverse(s):\n    return s\n"
GOOD_REPLY = "```python\ndef reverse(s):\n    return s[::-1]\n```"
WRONG_REPLY = "```python\ndef reverse(s):\n    return s\n```"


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


def test_calibrate_with_a_fake_model(make_task_folder, fake_server, monkeypatch, capsys):
    server = fake_server([GOOD_REPLY] * 3)
    monkeypatch.setenv("TASKFORGE_API_KEY", "secret")
    folder = make_task_folder()

    code = main(
        [
            "calibrate",
            str(folder),
            "--model",
            "test-model",
            "--base-url",
            server.base_url,
            "--attempts",
            "3",
        ]
    )

    output = capsys.readouterr().out
    assert code == 0
    assert "too_easy" in output
    assert "3/3" in output
    assert "summary: 0 in_range, 1 too_easy, 0 too_hard" in output
    assert "failed most often" not in output
    assert server.requests[0]["authorization"] == "Bearer secret"


def test_calibrate_needs_a_model(make_task_folder, monkeypatch, capsys):
    monkeypatch.delenv("TASKFORGE_MODEL", raising=False)
    folder = make_task_folder()
    assert main(["calibrate", str(folder)]) == 2
    assert "no model" in capsys.readouterr().out


def test_calibrate_stops_when_the_api_fails(make_task_folder, fake_server, capsys):
    server = fake_server([(401, {"error": "bad key"})])
    folder = make_task_folder()
    code = main(
        [
            "calibrate",
            str(folder),
            "--model",
            "test-model",
            "--base-url",
            server.base_url,
            "--attempts",
            "2",
        ]
    )
    assert code == 2
    assert "model API failed" in capsys.readouterr().out


def test_calibrate_reports_a_broken_task_and_continues(make_task_folder, fake_server, capsys):
    server = fake_server([])
    folder = make_task_folder(solution=WRONG_SOLUTION)
    code = main(
        [
            "calibrate",
            str(folder),
            "--model",
            "test-model",
            "--base-url",
            server.base_url,
            "--attempts",
            "2",
        ]
    )
    assert code == 1
    assert "ERROR" in capsys.readouterr().out
    assert server.requests == []


def test_calibrate_shows_failed_tests_and_saves_attempts(
    make_task_folder, fake_server, tmp_path, capsys
):
    server = fake_server([WRONG_REPLY, GOOD_REPLY])
    folder = make_task_folder()
    out = tmp_path / "out"

    code = main(
        [
            "calibrate",
            str(folder),
            "--model",
            "test-model",
            "--base-url",
            server.base_url,
            "--attempts",
            "2",
            "--save-attempts",
            str(out),
        ]
    )

    output = capsys.readouterr().out
    assert code == 0
    assert "failed most often: test_basic (1/2)" in output
    saved = sorted(path.name for path in (out / "reverse-string").iterdir())
    assert saved == ["attempt-01-fail.log", "attempt-01-fail.py", "attempt-02-pass.py"]
    log = (out / "reverse-string" / "attempt-01-fail.log").read_text(encoding="utf-8")
    assert "test_basic" in log
