import pytest

from taskforge.loader import load_task
from taskforge.model import (
    ModelError,
    OpenAICompatibleSolver,
    build_messages,
    extract_code,
    parse_wait_hint,
)


@pytest.fixture
def task(make_task_folder):
    return load_task(make_task_folder())


def test_extract_code_from_python_block():
    reply = "Here you go:\n```python\ndef f():\n    return 1\n```\nHope it helps."
    assert extract_code(reply) == "def f():\n    return 1\n"


def test_extract_code_from_plain_block():
    assert extract_code("```\nx = 1\n```") == "x = 1\n"


def test_extract_code_uses_the_first_block():
    reply = "```python\nx = 1\n```\nExample:\n```python\nprint(x)\n```"
    assert extract_code(reply) == "x = 1\n"


def test_extract_code_without_fences():
    assert extract_code("  x = 1  ") == "x = 1\n"


def test_build_messages_contains_the_prompt(task):
    messages = build_messages(task)
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"
    assert "reverse(s)" in messages[1]["content"]


def test_solver_returns_the_extracted_code(fake_server, task):
    server = fake_server(["```python\ndef reverse(s):\n    return s[::-1]\n```"])
    solver = OpenAICompatibleSolver(model="test-model", base_url=server.base_url)
    assert solver(task) == "def reverse(s):\n    return s[::-1]\n"


def test_request_contents(fake_server, task):
    server = fake_server(["x = 1"])
    solver = OpenAICompatibleSolver(
        model="test-model",
        base_url=server.base_url,
        api_key="secret",
        temperature=0.5,
    )
    solver(task)

    request = server.requests[0]
    assert request["path"] == "/chat/completions"
    assert request["authorization"] == "Bearer secret"
    assert request["user_agent"].startswith("taskforge/")
    assert request["body"]["model"] == "test-model"
    assert request["body"]["temperature"] == 0.5
    assert "reverse(s)" in request["body"]["messages"][1]["content"]


def test_no_api_key_means_no_authorization_header(fake_server, task):
    server = fake_server(["x = 1"])
    solver = OpenAICompatibleSolver(model="test-model", base_url=server.base_url)
    solver(task)
    assert server.requests[0]["authorization"] is None


def test_retries_after_rate_limit(fake_server, task):
    server = fake_server([(429, {"error": "slow down"}), "x = 1"])
    delays = []
    solver = OpenAICompatibleSolver(
        model="test-model",
        base_url=server.base_url,
        retry_delay=1.0,
        sleep=delays.append,
    )
    assert solver(task) == "x = 1\n"
    assert len(server.requests) == 2
    assert delays == [1.0]


def test_waits_as_long_as_the_api_asks(fake_server, task):
    message = "Rate limit reached. Please try again in 2.5s. Need more tokens?"
    server = fake_server([(429, {"error": {"message": message}}), "x = 1"])
    delays = []
    solver = OpenAICompatibleSolver(
        model="test-model",
        base_url=server.base_url,
        retry_delay=1.0,
        sleep=delays.append,
    )
    assert solver(task) == "x = 1\n"
    assert delays == [3.5]


def test_stops_when_the_api_asks_for_a_very_long_wait(fake_server, task):
    message = "Rate limit reached. Please try again in 7m12s."
    server = fake_server([(429, {"error": {"message": message}})])
    delays = []
    solver = OpenAICompatibleSolver(
        model="test-model",
        base_url=server.base_url,
        sleep=delays.append,
    )
    with pytest.raises(ModelError, match="asks us to wait"):
        solver(task)
    assert len(server.requests) == 1
    assert delays == []


def test_gives_up_after_max_retries(fake_server, task):
    server = fake_server([(503, {"error": "busy"})] * 3)
    delays = []
    solver = OpenAICompatibleSolver(
        model="test-model",
        base_url=server.base_url,
        max_retries=2,
        retry_delay=1.0,
        sleep=delays.append,
    )
    with pytest.raises(ModelError, match="giving up"):
        solver(task)
    assert len(server.requests) == 3
    assert delays == [1.0, 2.0]


def test_auth_error_is_not_retried(fake_server, task):
    server = fake_server([(401, {"error": "bad key"})])
    delays = []
    solver = OpenAICompatibleSolver(
        model="test-model",
        base_url=server.base_url,
        sleep=delays.append,
    )
    with pytest.raises(ModelError, match="401"):
        solver(task)
    assert len(server.requests) == 1
    assert delays == []


def test_unexpected_reply_format_is_an_error(fake_server, task):
    server = fake_server([(200, {"unexpected": True})])
    solver = OpenAICompatibleSolver(model="test-model", base_url=server.base_url)
    with pytest.raises(ModelError, match="unexpected response"):
        solver(task)


def test_unreachable_server_is_an_error(fake_server, task):
    server = fake_server([])
    url = server.base_url
    server.close()
    solver = OpenAICompatibleSolver(model="test-model", base_url=url, max_retries=0)
    with pytest.raises(ModelError, match="could not reach"):
        solver(task)


def test_wait_hint_from_text():
    assert parse_wait_hint(None, "Please try again in 5.0325s. Need more?") == pytest.approx(5.0325)
    assert parse_wait_hint(None, "try again in 1m27.2s.") == pytest.approx(87.2)
    assert parse_wait_hint(None, "try again in 250ms") == pytest.approx(0.25)
    assert parse_wait_hint(None, "try again in 2h3m") == pytest.approx(7380)
    assert parse_wait_hint(None, "something else") is None
    assert parse_wait_hint(None, "try again in 5 minutes") is None


def test_wait_hint_from_header():
    assert parse_wait_hint({"Retry-After": "7"}, "") == 7.0
    assert parse_wait_hint({"Retry-After": "soon"}, "try again in 2s") == pytest.approx(2.0)
    assert parse_wait_hint({}, "") is None
