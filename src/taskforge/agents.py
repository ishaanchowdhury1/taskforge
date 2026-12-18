"""LangGraph author, checker, and reviewer workflow for drafting new tasks.

LangGraph is imported lazily inside ``build_author_graph()`` so core TaskForge
commands work without installing the optional ``[agents]`` extra.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypedDict

from taskforge.flaky import check_flaky
from taskforge.hacks import check_hacks
from taskforge.lint import lint_tasks
from taskforge.model import DEFAULT_BASE_URL, OpenAICompatibleSolver
from taskforge.mutation import evaluate_strength
from taskforge.runner import DEFAULT_TIMEOUT, verify_golden
from taskforge.schema import Task

ModelClient = Callable[[list[dict[str, str]]], str]

JSON_FENCE = re.compile(r"```(?:json)?[ \t]*\n(.*?)```", re.DOTALL | re.IGNORECASE)

AUTHOR_SYSTEM_PROMPT = (
    "You design self-contained Python coding tasks for TaskForge. "
    "Reply with a single JSON object containing keys: "
    '"id" (kebab-case 3-64 chars), "title", "tags" (list of strings), '
    '"prompt" (unambiguous specification stating every rule tests check), '
    '"golden_solution" (valid Python for solution.py), and '
    '"tests" (deterministic pytest code importing from solution).'
)

REVIEWER_SYSTEM_PROMPT = (
    "You review TaskForge tasks against quality check results. "
    'Reply with a single JSON object: {"accepted": true/false, "feedback": "..."}. '
    "Only accept if all checks passed and the prompt clearly states every tested rule."
)


class AuthorState(TypedDict):
    """State passed through the author -> checker -> reviewer LangGraph."""

    description: str
    round: int
    max_rounds: int
    draft: dict[str, Any] | None
    task: Task | None
    parse_error: str | None
    checks: dict[str, Any]
    all_checks_passed: bool
    accepted: bool
    feedback: str
    history: list[dict[str, Any]]


@dataclass(frozen=True)
class AuthorResult:
    """Final outcome of running the author/reviewer graph."""

    accepted: bool
    rounds: int
    task: Task | None
    checks: dict[str, Any]
    feedback: str
    history: list[dict[str, Any]] = field(default_factory=list)


def make_openai_client(
    model: str,
    base_url: str = DEFAULT_BASE_URL,
    api_key: str | None = None,
    temperature: float = 0.4,
    max_tokens: int = 3000,
    reasoning_effort: str | None = None,
) -> ModelClient:
    """Create an injectable chat-completion client backed by OpenAICompatibleSolver."""
    solver = OpenAICompatibleSolver(
        model=model,
        base_url=base_url,
        api_key=api_key,
        temperature=temperature,
        max_tokens=max_tokens,
        reasoning_effort=reasoning_effort,
    )
    return solver.chat


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    match = JSON_FENCE.search(text)
    if match:
        text = match.group(1).strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if len(slug) < 3:
        slug = "draft-task"
    return slug[:64]


def _parse_task_draft(raw: str, description: str) -> tuple[dict[str, Any] | None, Task | None, str | None]:
    try:
        payload = _extract_json_object(raw)
    except Exception as error:
        return None, None, f"invalid author JSON: {error}"

    task_id = payload.get("id") or _slugify(description)
    normalized = {
        "id": task_id,
        "title": payload.get("title", description[:120]),
        "tags": payload.get("tags", []),
        "prompt": payload.get("prompt", ""),
        "golden_solution": payload.get("golden_solution", ""),
        "tests": payload.get("tests", ""),
    }
    try:
        task = Task(**normalized)
    except Exception as error:
        return normalized, None, f"invalid task schema: {error}"
    return normalized, task, None


def _run_all_checks(
    task: Task,
    *,
    min_strength: float,
    max_mutants: int,
    flaky_runs: int,
    timeout: float,
) -> tuple[dict[str, Any], bool]:
    verify_res = verify_golden(task, timeout=timeout)
    checks: dict[str, Any] = {
        "verify": {
            "passed": verify_res.passed,
            "timed_out": verify_res.timed_out,
            "duration": verify_res.duration,
            "output": (verify_res.stderr or verify_res.stdout).strip()[-500:],
        }
    }

    if verify_res.passed:
        strength_res = evaluate_strength(
            task,
            max_mutants=max_mutants,
            min_score=min_strength,
            timeout=timeout,
        )
        checks["strength"] = {
            "score": strength_res.score,
            "strong": strength_res.strong,
            "killed": strength_res.killed,
            "total": strength_res.total,
            "survivors": [
                {"lineno": m.lineno, "description": m.description}
                for m in strength_res.survivors[:8]
            ],
        }
        flaky_res = check_flaky(task, runs=flaky_runs, timeout=timeout)
        checks["flaky"] = {
            "flaky": flaky_res.flaky,
            "all_passed": flaky_res.all_passed,
            "reasons": flaky_res.reasons,
        }
    else:
        checks["strength"] = {"strong": False, "score": 0.0, "skipped": True}
        checks["flaky"] = {"flaky": False, "all_passed": False, "skipped": True}

    hacks_res = check_hacks(task, timeout=timeout)
    checks["hacks"] = {
        "clean": hacks_res.clean,
        "passed_cheats": hacks_res.passed_cheats,
    }

    lint_res = lint_tasks([task])
    checks["lint"] = {
        "clean": lint_res.clean,
        "issues": [issue.message for issue in lint_res.issues],
    }

    all_ok = (
        verify_res.passed
        and bool(checks["strength"]["strong"])
        and not bool(checks["flaky"]["flaky"])
        and bool(checks["flaky"]["all_passed"])
        and hacks_res.clean
        and lint_res.clean
    )
    return checks, all_ok


def _summarize_check_failures(checks: dict[str, Any], parse_error: str | None) -> list[str]:
    if parse_error:
        return [parse_error]
    problems: list[str] = []
    if not checks.get("verify", {}).get("passed"):
        problems.append("verify failed: golden solution did not pass tests")
    strength = checks.get("strength", {})
    if not strength.get("strong") and not strength.get("skipped"):
        survivors = ", ".join(
            f"line {s['lineno']} ({s['description']})"
            for s in strength.get("survivors", [])[:4]
        )
        problems.append(
            f"strength {strength.get('score', 0):.0%} below target; survivors: {survivors}"
        )
    flaky = checks.get("flaky", {})
    if flaky.get("flaky"):
        problems.append(f"flaky tests: {'; '.join(flaky.get('reasons', []))}")
    hacks = checks.get("hacks", {})
    if not hacks.get("clean"):
        problems.append(f"reward hacks passed: {', '.join(hacks.get('passed_cheats', []))}")
    lint = checks.get("lint", {})
    if not lint.get("clean"):
        problems.append(f"lint issues: {'; '.join(lint.get('issues', []))}")
    return problems


def build_author_graph(
    author_model: ModelClient,
    reviewer_model: ModelClient | None = None,
    *,
    min_strength: float = 0.8,
    max_mutants: int = 40,
    flaky_runs: int = 2,
    timeout: float = DEFAULT_TIMEOUT,
) -> Any:
    """Build and compile the LangGraph author -> checker -> reviewer workflow."""
    from langgraph.graph import END, StateGraph

    reviewer_fn = reviewer_model or author_model

    def author_node(state: AuthorState) -> dict[str, Any]:
        next_round = state["round"] + 1
        user_parts = [f"Task description: {state['description']}"]
        if state.get("feedback"):
            user_parts.append(f"Previous round feedback to address:\n{state['feedback']}")
        if state.get("draft"):
            user_parts.append(f"Previous draft JSON:\n{json.dumps(state['draft'])}")
        messages = [
            {"role": "system", "content": AUTHOR_SYSTEM_PROMPT},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ]
        reply = author_model(messages)
        draft, task, parse_error = _parse_task_draft(reply, state["description"])
        return {
            "round": next_round,
            "draft": draft,
            "task": task,
            "parse_error": parse_error,
        }

    def checker_node(state: AuthorState) -> dict[str, Any]:
        task = state.get("task")
        if task is None:
            return {
                "checks": {"parse_error": state.get("parse_error") or "no draft"},
                "all_checks_passed": False,
            }
        checks, all_ok = _run_all_checks(
            task,
            min_strength=min_strength,
            max_mutants=max_mutants,
            flaky_runs=flaky_runs,
            timeout=timeout,
        )
        return {"checks": checks, "all_checks_passed": all_ok}

    def reviewer_node(state: AuthorState) -> dict[str, Any]:
        review_payload = {
            "round": state["round"],
            "description": state["description"],
            "draft": state.get("draft"),
            "checks": state.get("checks", {}),
            "all_checks_passed": state.get("all_checks_passed", False),
        }
        messages = [
            {"role": "system", "content": REVIEWER_SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(review_payload)},
        ]
        raw_review = reviewer_fn(messages)
        try:
            review_obj = _extract_json_object(raw_review)
            model_accepted = bool(review_obj.get("accepted", False))
            model_feedback = str(review_obj.get("feedback", "")).strip()
        except Exception:
            model_accepted = False
            model_feedback = raw_review.strip() or "reviewer returned invalid JSON"

        failures = _summarize_check_failures(
            state.get("checks", {}), state.get("parse_error")
        )
        accepted = bool(state.get("all_checks_passed")) and model_accepted
        if not accepted:
            feedback_parts = []
            if failures:
                feedback_parts.extend(failures)
            if model_feedback:
                feedback_parts.append(model_feedback)
            feedback = "; ".join(feedback_parts) or "revision requested"
        else:
            feedback = model_feedback or "accepted"

        history = list(state.get("history", []))
        history.append(
            {
                "round": state["round"],
                "all_checks_passed": bool(state.get("all_checks_passed")),
                "accepted": accepted,
                "feedback": feedback,
            }
        )
        return {
            "accepted": accepted,
            "feedback": feedback,
            "history": history,
        }

    def route_after_reviewer(state: AuthorState) -> str:
        if state["accepted"] or state["round"] >= state["max_rounds"]:
            return END
        return "author"

    graph = StateGraph(AuthorState)
    graph.add_node("author", author_node)
    graph.add_node("checker", checker_node)
    graph.add_node("reviewer", reviewer_node)
    graph.set_entry_point("author")
    graph.add_edge("author", "checker")
    graph.add_edge("checker", "reviewer")
    graph.add_conditional_edges(
        "reviewer",
        route_after_reviewer,
        {"author": "author", END: END},
    )
    return graph.compile()


def run_author_workflow(
    description: str,
    author_model: ModelClient,
    reviewer_model: ModelClient | None = None,
    *,
    max_rounds: int = 3,
    min_strength: float = 0.8,
    max_mutants: int = 40,
    flaky_runs: int = 2,
    timeout: float = DEFAULT_TIMEOUT,
) -> AuthorResult:
    """Run the author/checker/reviewer loop up to `max_rounds` rounds."""
    if max_rounds < 1:
        raise ValueError("max_rounds must be at least 1")
    app = build_author_graph(
        author_model=author_model,
        reviewer_model=reviewer_model,
        min_strength=min_strength,
        max_mutants=max_mutants,
        flaky_runs=flaky_runs,
        timeout=timeout,
    )
    initial_state: AuthorState = {
        "description": description,
        "round": 0,
        "max_rounds": max_rounds,
        "draft": None,
        "task": None,
        "parse_error": None,
        "checks": {},
        "all_checks_passed": False,
        "accepted": False,
        "feedback": "",
        "history": [],
    }
    final_state = app.invoke(initial_state)
    return AuthorResult(
        accepted=final_state["accepted"],
        rounds=final_state["round"],
        task=final_state.get("task"),
        checks=final_state.get("checks", {}),
        feedback=final_state.get("feedback", ""),
        history=final_state.get("history", []),
    )


def save_task_folder(task: Task, output_root: str | Path) -> Path:
    """Write a Task to `<output_root>/<task.id>/` in standard TaskForge layout."""
    folder = Path(output_root) / task.id
    folder.mkdir(parents=True, exist_ok=True)
    meta = {"title": task.title, "tags": task.tags}
    (folder / "task.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    (folder / "prompt.md").write_text(task.prompt.strip() + "\n", encoding="utf-8")
    (folder / "solution.py").write_text(task.golden_solution, encoding="utf-8")
    (folder / "test_solution.py").write_text(task.tests, encoding="utf-8")
    return folder
