import asyncio

import pytest

from taskforge.mcp_server import create_server, lint_tasks, strength_score, verify_task


def _sample_task_kwargs():
    return {
        "task_id": "mcp-sample",
        "title": "Sample MCP task",
        "prompt": "Write a function double_or_zero(n) returning 2*n if n > 0 else 0.",
        "golden_solution": (
            "def double_or_zero(n):\n"
            "    if n > 0:\n        return n * 2\n"
            "    return 0\n"
        ),
        "tests": (
            "from solution import double_or_zero\n\n"
            "def test_double():\n"
            "    assert double_or_zero(1) == 2\n"
            "    assert double_or_zero(3) == 6\n"
            "    assert double_or_zero(0) == 0\n"
            "    assert double_or_zero(-2) == 0\n"
        ),
    }


def test_verify_task_inline_and_folder(make_task_folder):
    ok = verify_task(**_sample_task_kwargs())
    assert ok["task_id"] == "mcp-sample"
    assert ok["passed"] is True

    bad_kwargs = _sample_task_kwargs()
    bad_kwargs["golden_solution"] = "def double_or_zero(n):\n    return 0\n"
    bad = verify_task(**bad_kwargs)
    assert bad["passed"] is False

    folder = make_task_folder(name="mcp-folder-task")
    folder_res = verify_task(str(folder))
    assert folder_res["task_id"] == "mcp-folder-task"
    assert folder_res["passed"] is True


def test_strength_score_inline_and_folder(make_task_folder):
    strong = strength_score(**_sample_task_kwargs(), min_score=0.7)
    assert strong["task_id"] == "mcp-sample"
    assert strong["score"] >= 0.7
    assert strong["strong"] is True

    folder = make_task_folder(name="mcp-strength-task")
    folder_res = strength_score(str(folder))
    assert folder_res["score"] == 1.0
    assert folder_res["survivors"] == []


def test_lint_tasks_inline_and_folder(make_task_folder):
    clean = lint_tasks(tasks=[_sample_task_kwargs()])
    assert clean["clean"] is True
    assert clean["issues"] == []

    # Default fixture only checks one hard-coded input for reverse('abc').
    folder = make_task_folder(name="mcp-lint-task")
    flagged = lint_tasks(str(folder))
    assert flagged["clean"] is False
    assert flagged["issues"][0]["kind"] == "single_input_test"


def test_mcp_server_registers_three_tools():
    pytest.importorskip("mcp")
    server = create_server()
    tools = asyncio.run(server.list_tools())
    names = {tool.name for tool in tools}
    assert {"verify_task", "strength_score", "lint_tasks"}.issubset(names)
