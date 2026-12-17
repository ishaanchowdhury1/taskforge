import pytest

from taskforge.cli import main
from taskforge.loader import load_task
from taskforge.model import OpenAICompatibleSolver

GOOD_REPLY = "```python\ndef reverse(s):\n    return s[::-1]\n```"


@pytest.fixture
def task(make_task_folder):
    return load_task(make_task_folder())


def test_request_has_an_output_limit_and_optional_reasoning_effort(fake_server, task):
    server = fake_server(["x = 1", "x = 1"])
    OpenAICompatibleSolver(model="m", base_url=server.base_url, max_tokens=123)(task)
    body = server.requests[0]["body"]
    assert body["max_tokens"] == 123
    assert "reasoning_effort" not in body

    OpenAICompatibleSolver(model="m", base_url=server.base_url, reasoning_effort="low")(task)
    assert server.requests[1]["body"]["reasoning_effort"] == "low"


def test_empty_reply_is_asked_again(fake_server, task):
    server = fake_server(["", "   \n", "x = 1"])
    solver = OpenAICompatibleSolver(model="m", base_url=server.base_url)
    assert solver(task) == "x = 1\n"
    assert len(server.requests) == 3


def test_empty_replies_stop_after_the_limit(fake_server, task):
    server = fake_server([""] * 5)
    solver = OpenAICompatibleSolver(model="m", base_url=server.base_url, empty_retries=1)
    assert solver(task) == "\n"
    assert len(server.requests) == 2


def test_calibrate_sends_reasoning_effort_and_limit(make_task_folder, fake_server):
    server = fake_server([GOOD_REPLY])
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
            "1",
            "--reasoning-effort",
            "low",
            "--max-tokens",
            "500",
        ]
    )
    assert code == 0
    body = server.requests[0]["body"]
    assert body["reasoning_effort"] == "low"
    assert body["max_tokens"] == 500
