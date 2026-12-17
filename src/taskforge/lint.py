"""Static quality lint checks for TaskForge tasks.

Checks three common task authoring bugs using lightweight heuristics (no extra
dependencies):

1. Near-identical prompts:
   Each prompt is tokenized into lowercase alphanumeric words, and pairwise
   Jaccard similarity (|A & B| / |A | B|) is computed. Pairs at or above the
   similarity threshold (default 0.80) are flagged as potential duplicates.

2. Prompt leaks golden solution code:
   The golden solution is checked against the prompt in two ways:
   - Normalized full-code substring check (whitespace collapsed, ignoring
     trivial solutions shorter than 25 characters).
   - Non-boilerplate implementation lines (excluding imports, function/class
     headers, and short single-word lines): if two or more implementation
     lines, at least half of all implementation lines, or any single line of at
     least 30 characters appears verbatim in the prompt, the task is flagged.

3. Single hard-coded input per function in tests:
   Parses the test file with ``ast`` and collects calls inside ``test_*``
   functions for every public function or method exported by the golden
   solution. Calls inside loops or ``@pytest.mark.parametrize`` with multiple
   cases count as dynamic/multi-input; otherwise, if a tested callable is only
   ever invoked with a single hard-coded literal argument tuple, it is flagged.
"""

import ast
import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from taskforge.schema import Task

DEFAULT_SIMILARITY_THRESHOLD = 0.80
TOKEN_RE = re.compile(r"[a-z0-9_]+")
BOILERPLATE_PREFIXES = ("def ", "async def ", "class ", "import ", "from ", "@")


@dataclass(frozen=True)
class LintIssue:
    """One lint warning or error found on a task."""

    task_id: str
    kind: str  # "duplicate_prompt", "solution_leakage", or "single_input_test"
    message: str


@dataclass(frozen=True)
class LintResult:
    """Aggregated lint issues across a collection of tasks."""

    task_ids: list[str]
    issues: list[LintIssue] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not self.issues


def _tokenize(text: str) -> set[str]:
    return set(TOKEN_RE.findall(text.lower()))


def prompt_similarity(prompt_a: str, prompt_b: str) -> float:
    """Return Jaccard word-token overlap in [0.0, 1.0] between two prompts."""
    tokens_a = _tokenize(prompt_a)
    tokens_b = _tokenize(prompt_b)
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


def find_duplicate_prompts(
    tasks: Sequence[Task],
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
) -> list[LintIssue]:
    """Flag pairs of tasks whose prompts share at least `threshold` Jaccard overlap."""
    issues: list[LintIssue] = []
    for i in range(len(tasks)):
        for j in range(i + 1, len(tasks)):
            score = prompt_similarity(tasks[i].prompt, tasks[j].prompt)
            if score >= threshold:
                pct = f"{score:.0%}"
                issues.append(
                    LintIssue(
                        task_id=tasks[i].id,
                        kind="duplicate_prompt",
                        message=f"prompt is {pct} similar to '{tasks[j].id}'",
                    )
                )
                issues.append(
                    LintIssue(
                        task_id=tasks[j].id,
                        kind="duplicate_prompt",
                        message=f"prompt is {pct} similar to '{tasks[i].id}'",
                    )
                )
    return issues


def check_solution_leakage(task: Task) -> list[LintIssue]:
    """Detect whether a task's prompt contains code from its golden solution."""
    normalized_prompt = re.sub(r"\s+", " ", task.prompt).strip()
    normalized_solution = re.sub(r"\s+", " ", task.golden_solution).strip()
    if len(normalized_solution) >= 25 and normalized_solution in normalized_prompt:
        return [
            LintIssue(
                task_id=task.id,
                kind="solution_leakage",
                message="prompt contains the golden solution code",
            )
        ]

    impl_lines: list[str] = []
    for raw_line in task.golden_solution.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith(BOILERPLATE_PREFIXES):
            continue
        if len(stripped) < 12:
            continue
        impl_lines.append(stripped)

    if not impl_lines:
        return []

    prompt_lines = {line.strip() for line in task.prompt.splitlines()}
    leaked = [
        line
        for line in impl_lines
        if line in prompt_lines or line in task.prompt
    ]
    if (
        len(leaked) >= 2
        or any(len(line) >= 30 for line in leaked)
        or (len(leaked) >= 1 and len(leaked) * 2 >= len(impl_lines))
    ):
        return [
            LintIssue(
                task_id=task.id,
                kind="solution_leakage",
                message=f"prompt leaks golden solution line(s) (e.g. {leaked[0]!r})",
            )
        ]
    return []


def _exported_callables(task: Task) -> set[str]:
    """Return public function and method names defined in golden_solution."""
    names: set[str] = set()
    try:
        tree = ast.parse(task.golden_solution)
    except SyntaxError:
        return names
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_"):
                names.add(node.name)
        elif isinstance(node, ast.ClassDef):
            if not node.name.startswith("_"):
                names.add(node.name)
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if not item.name.startswith("_"):
                        names.add(item.name)
    return names


def _is_literal_expr(node: ast.AST) -> bool:
    """Return True if node is composed solely of literal constants/containers."""
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        return _is_literal_expr(node.operand)
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return all(_is_literal_expr(elt) for elt in node.elts)
    if isinstance(node, ast.Dict):
        return all(
            (k is None or _is_literal_expr(k)) and _is_literal_expr(v)
            for k, v in zip(node.keys, node.values)
        )
    return False


def _parametrize_case_count(func_node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Estimate number of parametrized cases on a pytest test function (minimum 1)."""
    multiplier = 1
    for dec in func_node.decorator_list:
        if not isinstance(dec, ast.Call):
            continue
        is_parametrize = (
            isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize"
        ) or (isinstance(dec.func, ast.Name) and dec.func.id == "parametrize")
        if is_parametrize and len(dec.args) >= 2:
            values = dec.args[1]
            if isinstance(values, (ast.List, ast.Tuple, ast.Set)):
                multiplier *= max(1, len(values.elts))
            else:
                multiplier *= 2
    return multiplier


def _call_signature(call: ast.Call) -> str:
    args_sig = [ast.dump(arg) for arg in call.args]
    kw_sig = [f"{kw.arg}={ast.dump(kw.value)}" for kw in call.keywords]
    return f"({', '.join(args_sig + kw_sig)})"


def check_single_input_tests(task: Task) -> list[LintIssue]:
    """Flag functions whose tests only exercise a single hard-coded input."""
    targets = _exported_callables(task)
    if not targets:
        return []
    try:
        test_tree = ast.parse(task.tests)
    except SyntaxError:
        return []

    literal_sigs: dict[str, set[str]] = {name: set() for name in targets}
    has_args: dict[str, bool] = {name: False for name in targets}
    dynamic_calls: set[str] = set()

    for node in test_tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not node.name.startswith("test_"):
            continue

        cases = _parametrize_case_count(node)

        def visit_stmt_or_expr(item: ast.AST, in_loop: bool = False) -> None:
            if isinstance(item, (ast.For, ast.AsyncFor, ast.While)):
                for child in ast.iter_child_nodes(item):
                    visit_stmt_or_expr(child, in_loop=True)
                return
            if isinstance(item, ast.Call):
                callee: str | None = None
                if isinstance(item.func, ast.Name):
                    callee = item.func.id
                elif isinstance(item.func, ast.Attribute):
                    callee = item.func.attr
                if callee in targets:
                    if item.args or item.keywords:
                        has_args[callee] = True
                    all_literal = all(_is_literal_expr(a) for a in item.args) and all(
                        _is_literal_expr(kw.value) for kw in item.keywords
                    )
                    if cases > 1 or in_loop or not all_literal:
                        dynamic_calls.add(callee)
                    else:
                        literal_sigs[callee].add(_call_signature(item))
            for child in ast.iter_child_nodes(item):
                visit_stmt_or_expr(child, in_loop=in_loop)

        for stmt in node.body:
            visit_stmt_or_expr(stmt)

    issues: list[LintIssue] = []
    for name in sorted(targets):
        if name in dynamic_calls:
            continue
        sigs = literal_sigs[name]
        if has_args[name] and len(sigs) == 1:
            issues.append(
                LintIssue(
                    task_id=task.id,
                    kind="single_input_test",
                    message=f"tests only check one hard-coded input for '{name}'",
                )
            )
    return issues


def lint_tasks(
    tasks: Sequence[Task],
    similarity_threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
) -> LintResult:
    """Run duplicate-prompt, solution-leakage, and single-input-test checks."""
    if not 0.0 < similarity_threshold <= 1.0:
        raise ValueError("similarity_threshold must be in (0.0, 1.0]")

    issues: list[LintIssue] = []
    issues.extend(find_duplicate_prompts(tasks, threshold=similarity_threshold))
    for task in tasks:
        issues.extend(check_solution_leakage(task))
        issues.extend(check_single_input_tests(task))
    return LintResult(task_ids=[t.id for t in tasks], issues=issues)
