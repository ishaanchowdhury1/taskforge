from pathlib import Path

import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from taskforge.api import MAX_BODY_BYTES, create_app  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent


def make_payload(**overrides):
    data = {
        "id": "api-sample-task",
        "title": "Sample task",
        "prompt": "Write a function sign(n) returning -1, 0, or 1.",
        "golden_solution": (
            "def sign(n):\n"
            "    if n < 0:\n        return -1\n"
            "    if n == 0:\n        return 0\n"
            "    return 1\n"
        ),
        "tests": (
            "from solution import sign\n\n"
            "def test_sign():\n"
            "    assert sign(-3) == -1\n"
            "    assert sign(0) == 0\n"
            "    assert sign(4) == 1\n"
        ),
    }
    data.update(overrides)
    return data


def test_health_endpoint():
    from taskforge.api import app

    assert TestClient(app).get("/health").json() == {"status": "ok"}
    client = TestClient(create_app())
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_verify_endpoint_pass_and_fail():
    client = TestClient(create_app())

    ok_resp = client.post("/verify", json=make_payload())
    assert ok_resp.status_code == 200
    ok_body = ok_resp.json()
    assert ok_body["task_id"] == "api-sample-task"
    assert ok_body["passed"] is True
    assert ok_body["timed_out"] is False
    assert ok_body["duration"] > 0

    bad_resp = client.post(
        "/verify",
        json=make_payload(golden_solution="def sign(n):\n    return 0\n"),
    )
    assert bad_resp.status_code == 200
    assert bad_resp.json()["passed"] is False


def test_strength_endpoint_returns_score_and_survivors():
    client = TestClient(create_app())

    strong_resp = client.post("/strength", json=make_payload())
    assert strong_resp.status_code == 200
    strong_body = strong_resp.json()
    assert strong_body["task_id"] == "api-sample-task"
    assert strong_body["score"] == 1.0
    assert strong_body["strong"] is True
    assert strong_body["survivors"] == []

    weak_resp = client.post(
        "/strength",
        json=make_payload(
            tests=(
                "from solution import sign\n\n"
                "def test_only_pos():\n"
                "    assert sign(4) == 1\n"
            )
        ),
    )
    assert weak_resp.status_code == 200
    weak_body = weak_resp.json()
    assert weak_body["score"] < 1.0
    assert len(weak_body["survivors"]) > 0
    assert "lineno" in weak_body["survivors"][0]


def test_strength_rejects_broken_golden_solution():
    client = TestClient(create_app())
    resp = client.post(
        "/strength",
        json=make_payload(golden_solution="def sign(n):\n    return 0\n"),
    )
    assert resp.status_code == 422


def test_rejects_request_bodies_over_200kb():
    client = TestClient(create_app())
    oversized_prompt = "x" * (MAX_BODY_BYTES + 1024)
    resp = client.post("/verify", json=make_payload(prompt=oversized_prompt))
    assert resp.status_code == 413
    assert "200 KB" in resp.json()["detail"]


def test_dockerfile_runs_as_non_root_and_documents_isolation():
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "USER taskforge" in dockerfile
    assert "--network=none" in dockerfile
    assert "no secret" in dockerfile.lower()
