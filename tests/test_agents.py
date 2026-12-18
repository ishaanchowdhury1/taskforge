import json

import pytest

pytest.importorskip("langgraph")

from taskforge.agents import run_author_workflow  # noqa: E402
from taskforge.cli import main  # noqa: E402
from taskforge.loader import load_task  # noqa: E402

WEAK_TASK_JSON = json.dumps(
    {
        "id": "classify-sign",
        "title": "Classify integer sign",
        "tags": ["math", "easy"],
        "prompt": "Write sign(n) returning -1 for negative, 0 for zero, and 1 for positive.",
        "golden_solution": (
            "def sign(n):\n"
            "    if n < 0:\n        return -1\n"
            "    if n == 0:\n        return 0\n"
            "    return 1\n"
        ),
        "tests": (
            "from solution import sign\n\n"
            "def test_pos_only():\n"
            "    assert sign(5) == 1\n"
        ),
    }
)

STRONG_TASK_JSON = json.dumps(
    {
        "id": "classify-sign",
        "title": "Classify integer sign",
        "tags": ["math", "easy"],
        "prompt": "Write sign(n) returning -1 for negative, 0 for zero, and 1 for positive.",
        "golden_solution": (
            "def sign(n):\n"
            "    if n < 0:\n        return -1\n"
            "    if n == 0:\n        return 0\n"
            "    return 1\n"
        ),
        "tests": (
            "from solution import sign\n\n"
            "def test_sign():\n"
            "    assert sign(-5) == -1\n"
            "    assert sign(0) == 0\n"
            "    assert sign(5) == 1\n"
        ),
    }
)


def test_author_workflow_accepts_good_task_in_one_round():
    author_calls = []
    reviewer_calls = []

    def fake_author(messages):
        author_calls.append(messages)
        return STRONG_TASK_JSON

    def fake_reviewer(messages):
        reviewer_calls.append(messages)
        return json.dumps({"accepted": True, "feedback": "looks good"})

    result = run_author_workflow(
        "classify integer sign",
        author_model=fake_author,
        reviewer_model=fake_reviewer,
        max_rounds=3,
        min_strength=0.8,
    )
    assert result.accepted is True
    assert result.rounds == 1
    assert result.task is not None
    assert result.task.id == "classify-sign"
    assert len(author_calls) == 1
    assert len(reviewer_calls) == 1


def test_author_workflow_revises_after_checker_and_reviewer_feedback():
    seen_feedback = []

    def fake_author(messages):
        user_msg = messages[-1]["content"]
        if "Previous round feedback" in user_msg:
            seen_feedback.append(user_msg)
            return STRONG_TASK_JSON
        return WEAK_TASK_JSON

    def fake_reviewer(messages):
        payload = json.loads(messages[-1]["content"])
        if payload["all_checks_passed"]:
            return json.dumps({"accepted": True, "feedback": "clean"})
        return json.dumps({"accepted": False, "feedback": "add negative and zero test cases"})

    result = run_author_workflow(
        "classify integer sign",
        author_model=fake_author,
        reviewer_model=fake_reviewer,
        max_rounds=3,
        min_strength=0.8,
    )
    assert result.accepted is True
    assert result.rounds == 2
    assert len(seen_feedback) == 1
    assert "add negative and zero test cases" in seen_feedback[0]


def test_author_workflow_stops_after_max_rounds():
    calls = {"n": 0}

    def always_bad_author(messages):
        calls["n"] += 1
        return "not valid json"

    def strict_reviewer(messages):
        # Even if reviewer mistakenly says accepted=True, checker failures block acceptance.
        return json.dumps({"accepted": True, "feedback": "approve anyway"})

    result = run_author_workflow(
        "broken task",
        author_model=always_bad_author,
        reviewer_model=strict_reviewer,
        max_rounds=3,
    )
    assert result.accepted is False
    assert result.rounds == 3
    assert calls["n"] == 3


def test_cli_author_with_fake_server_saves_task(fake_server, tmp_path, capsys):
    server = fake_server(
        [
            STRONG_TASK_JSON,
            json.dumps({"accepted": True, "feedback": "approved"}),
        ]
    )
    out_dir = tmp_path / "tasks_new"
    code = main(
        [
            "author",
            "classify integer sign",
            "--out",
            str(out_dir),
            "--model",
            "fake-model",
            "--base-url",
            server.base_url,
            "--min-score",
            "0.8",
        ]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert "ACCEPTED classify-sign" in out
    saved = load_task(out_dir / "classify-sign")
    assert saved.id == "classify-sign"
    assert len(server.requests) == 2


def test_cli_author_requires_model(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("TASKFORGE_MODEL", raising=False)
    assert main(["author", "something", "--out", str(tmp_path)]) == 2
    assert "no model" in capsys.readouterr().out
