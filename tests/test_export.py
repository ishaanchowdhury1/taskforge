import json

import pytest

from taskforge.cli import main
from taskforge.export import export_tasks
from taskforge.schema import Task

GOOD_REPLY = "```python\ndef reverse(s):\n    return s[::-1]\n```"
WRONG_REPLY = "```python\ndef reverse(s):\n    return s\n```"


def _write_task_folder(root, task_id, prompt, solution, tests, tags=None):
    folder = root / task_id
    folder.mkdir()
    (folder / "task.json").write_text(
        json.dumps({"title": f"Task {task_id}", "tags": tags or []}),
        encoding="utf-8",
    )
    (folder / "prompt.md").write_text(prompt, encoding="utf-8")
    (folder / "solution.py").write_text(solution, encoding="utf-8")
    (folder / "test_solution.py").write_text(tests, encoding="utf-8")
    return folder


def test_calibrate_json_writes_full_metrics(make_task_folder, fake_server, tmp_path):
    # 1 pass out of 5 -> 20% (in_range), failed_tests populated, not confident at n=5.
    server = fake_server([GOOD_REPLY] + [WRONG_REPLY] * 4)
    folder = make_task_folder()
    report_path = tmp_path / "reports" / "cal.json"

    code = main(
        [
            "calibrate",
            str(folder),
            "--model",
            "test-model",
            "--base-url",
            server.base_url,
            "--attempts",
            "5",
            "--json",
            str(report_path),
        ]
    )
    assert code == 0
    assert report_path.is_file()
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["model"] == "test-model"
    assert data["target_band"] == [0.1, 0.3]
    assert len(data["results"]) == 1

    entry = data["results"][0]
    assert entry["task_id"] == "reverse-string"
    assert entry["attempts"] == 5
    assert entry["passes"] == 1
    assert entry["solve_rate"] == pytest.approx(0.2)
    assert 0.0 < entry["ci_low"] < 0.2 < entry["ci_high"] < 1.0
    assert entry["verdict"] == "in_range"
    assert entry["confident"] is False
    assert entry["failed_tests"] == {"test_basic": 4}


def test_export_filters_quality_and_only_in_range(tmp_path):
    good_task = Task(
        id="good-sign",
        title="Sign function",
        prompt="Write sign(n) returning -1, 0, or 1.",
        golden_solution=(
            "def sign(n):\n"
            "    if n < 0:\n        return -1\n"
            "    if n == 0:\n        return 0\n"
            "    return 1\n"
        ),
        tests=(
            "from solution import sign\n\n"
            "def test_sign():\n"
            "    assert sign(-2) == -1\n"
            "    assert sign(0) == 0\n"
            "    assert sign(2) == 1\n"
        ),
        tags=["easy"],
    )
    weak_task = Task(
        id="weak-sign",
        title="Weak sign",
        prompt="Write sign_weak(n) returning -1, 0, or 1.",
        golden_solution=good_task.golden_solution.replace("sign", "sign_weak"),
        tests=(
            "from solution import sign_weak\n\n"
            "def test_only_one():\n"
            "    assert sign_weak(2) == 1\n"
        ),
    )

    out_all = tmp_path / "all.jsonl"
    res_all = export_tasks([good_task, weak_task], out_all, min_score=0.8)
    assert res_all.exported_ids == ["good-sign"]
    assert "weak-sign" in res_all.skipped

    rows = [json.loads(line) for line in out_all.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1
    assert rows[0]["task_id"] == "good-sign"
    assert rows[0]["prompt"] == good_task.prompt
    assert rows[0]["golden_solution"] == good_task.golden_solution

    # Test --only-in-range filtering with saved calibration JSON
    cal_file = tmp_path / "cal.json"
    cal_file.write_text(
        json.dumps(
            {
                "results": [
                    {"task_id": "good-sign", "verdict": "too_easy"},
                    {"task_id": "weak-sign", "verdict": "in_range"},
                ]
            }
        ),
        encoding="utf-8",
    )
    out_filtered = tmp_path / "filtered.jsonl"
    res_filtered = export_tasks(
        [good_task, weak_task],
        out_filtered,
        only_in_range=cal_file,
    )
    assert res_filtered.exported_ids == []
    assert "good-sign" in res_filtered.skipped


def test_cli_export_with_only_in_range(tmp_path, capsys):
    tasks_dir = tmp_path / "tasks"
    tasks_dir.mkdir()
    _write_task_folder(
        tasks_dir,
        "good-one",
        "Write sign(n) returning -1, 0, or 1.\n",
        "def sign(n):\n    if n < 0:\n        return -1\n    if n == 0:\n        return 0\n    return 1\n",
        "from solution import sign\n\ndef test_sign():\n    assert sign(-1) == -1\n    assert sign(0) == 0\n    assert sign(1) == 1\n",
        tags=["easy"],
    )
    _write_task_folder(
        tasks_dir,
        "skipped-easy",
        "Write inc(n) returning n + 1.\n",
        "def inc(n):\n    return n + 1\n",
        "from solution import inc\n\ndef test_inc():\n    assert inc(0) == 1\n    assert inc(5) == 6\n",
        tags=["easy"],
    )

    cal_file = tmp_path / "cal.json"
    cal_file.write_text(
        json.dumps(
            {
                "results": [
                    {"task_id": "good-one", "verdict": "in_range"},
                    {"task_id": "skipped-easy", "verdict": "too_easy"},
                ]
            }
        ),
        encoding="utf-8",
    )
    out_jsonl = tmp_path / "train.jsonl"
    code = main(
        [
            "export",
            str(tasks_dir),
            "--out",
            str(out_jsonl),
            "--only-in-range",
            str(cal_file),
        ]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert "EXPORTED good-one" in out
    assert "SKIP     skipped-easy" in out
    lines = out_jsonl.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["task_id"] == "good-one"


def test_cli_export_bad_calibration_json_is_error(make_task_folder, tmp_path):
    folder = make_task_folder()
    bad_cal = tmp_path / "missing.json"
    assert (
        main(
            [
                "export",
                str(folder),
                "--out",
                str(tmp_path / "out.jsonl"),
                "--only-in-range",
                str(bad_cal),
            ]
        )
        == 2
    )
