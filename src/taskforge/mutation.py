"""Mutation testing for task test suites.

Generates single-site AST mutants of a task's golden solution and runs the
task's tests against each mutant. A mutant is "killed" if the tests fail or
time out.

Note: some surviving mutants are harmless "equivalent" mutants whose behaviour
never differs from the golden solution on valid inputs. Surviving mutants are
therefore a to-do list for a reviewer, not automatic proof of weak tests.
"""

import ast
import copy
import random
from collections.abc import Callable
from dataclasses import dataclass

from taskforge.container import DEFAULT_ISOLATION
from taskforge.runner import DEFAULT_TIMEOUT, run_task, verify_golden
from taskforge.schema import Task

COMPARE_SWAPS: dict[type[ast.cmpop], tuple[type[ast.cmpop], str]] = {
    ast.Lt: (ast.LtE, "< -> <="),
    ast.LtE: (ast.Lt, "<= -> <"),
    ast.Gt: (ast.GtE, "> -> >="),
    ast.GtE: (ast.Gt, ">= -> >"),
    ast.Eq: (ast.NotEq, "== -> !="),
    ast.NotEq: (ast.Eq, "!= -> =="),
    ast.In: (ast.NotIn, "in -> not in"),
    ast.NotIn: (ast.In, "not in -> in"),
}

BINOP_SWAPS: dict[type[ast.operator], tuple[type[ast.operator], str]] = {
    ast.Add: (ast.Sub, "+ -> -"),
    ast.Sub: (ast.Add, "- -> +"),
    ast.Mult: (ast.FloorDiv, "* -> //"),
    ast.FloorDiv: (ast.Mult, "// -> *"),
    ast.Mod: (ast.FloorDiv, "% -> //"),
}

AUGASSIGN_SWAPS: dict[type[ast.operator], tuple[type[ast.operator], str]] = {
    ast.Add: (ast.Sub, "+= -> -="),
    ast.Sub: (ast.Add, "-= -> +="),
}

BOOLOP_SWAPS: dict[type[ast.boolop], tuple[type[ast.boolop], str]] = {
    ast.And: (ast.Or, "and -> or"),
    ast.Or: (ast.And, "or -> and"),
}


@dataclass(frozen=True)
class Mutant:
    """One mutated version of a golden solution."""

    index: int
    lineno: int
    description: str
    code: str


@dataclass(frozen=True)
class StrengthResult:
    """Mutation testing summary for one task.

    Note that some surviving mutants can be equivalent mutants, so survivors
    should be read as a review checklist rather than definitive proof of a flaw.
    """

    task_id: str
    total: int
    killed: int
    score: float
    strong: bool
    survivors: list[Mutant]
    possible_mutants: int = 0


def _iter_preorder(node: ast.AST):
    yield node
    for child in ast.iter_child_nodes(node):
        yield from _iter_preorder(child)


class _SingleSiteMutator(ast.NodeTransformer):
    """Apply a single mutation function to the node at a pre-order index."""

    def __init__(self, target_id: int, mutator: Callable[[ast.AST], ast.AST]) -> None:
        self._target_id = target_id
        self._mutator = mutator
        self._counter = 0

    def visit(self, node: ast.AST) -> ast.AST:
        current_id = self._counter
        self._counter += 1
        if current_id == self._target_id:
            return self._mutator(node)
        return super().generic_visit(node)


def _apply_mutation(
    tree: ast.AST,
    target_id: int,
    mutator: Callable[[ast.AST], ast.AST],
) -> str:
    cloned = copy.deepcopy(tree)
    mutated = _SingleSiteMutator(target_id, mutator).visit(cloned)
    ast.fix_missing_locations(mutated)
    return ast.unparse(mutated) + "\n"


def _collect_node_mutations(
    node: ast.AST,
) -> list[tuple[str, Callable[[ast.AST], ast.AST]]]:
    """Return (description, mutator) pairs applicable to a single AST node."""
    specs: list[tuple[str, Callable[[ast.AST], ast.AST]]] = []

    if isinstance(node, ast.Compare):
        for op_index, op in enumerate(node.ops):
            swap = COMPARE_SWAPS.get(type(op))
            if swap is None:
                continue
            new_op_cls, label = swap

            def _swap_cmp(target: ast.AST, idx: int = op_index, cls=new_op_cls) -> ast.AST:
                assert isinstance(target, ast.Compare)
                target.ops[idx] = cls()
                return target

            specs.append((label, _swap_cmp))

    elif isinstance(node, ast.BinOp):
        swap = BINOP_SWAPS.get(type(node.op))
        if swap is not None:
            new_op_cls, label = swap

            def _swap_binop(target: ast.AST, cls=new_op_cls) -> ast.AST:
                assert isinstance(target, ast.BinOp)
                target.op = cls()
                return target

            specs.append((label, _swap_binop))

    elif isinstance(node, ast.AugAssign):
        swap = AUGASSIGN_SWAPS.get(type(node.op))
        if swap is not None:
            new_op_cls, label = swap

            def _swap_aug(target: ast.AST, cls=new_op_cls) -> ast.AST:
                assert isinstance(target, ast.AugAssign)
                target.op = cls()
                return target

            specs.append((label, _swap_aug))

    elif isinstance(node, ast.BoolOp):
        swap = BOOLOP_SWAPS.get(type(node.op))
        if swap is not None:
            new_op_cls, label = swap

            def _swap_bool(target: ast.AST, cls=new_op_cls) -> ast.AST:
                assert isinstance(target, ast.BoolOp)
                target.op = cls()
                return target

            specs.append((label, _swap_bool))

    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):

        def _drop_not(target: ast.AST) -> ast.AST:
            assert isinstance(target, ast.UnaryOp)
            return target.operand

        specs.append(("removed 'not'", _drop_not))

    elif isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            flipped = not node.value

            def _flip_bool(target: ast.AST, val: bool = flipped) -> ast.AST:
                assert isinstance(target, ast.Constant)
                target.value = val
                return target

            specs.append((f"{node.value} -> {flipped}", _flip_bool))
        elif type(node.value) is int:
            bumped = node.value + 1

            def _bump_int(target: ast.AST, val: int = bumped) -> ast.AST:
                assert isinstance(target, ast.Constant)
                target.value = val
                return target

            specs.append((f"{node.value} -> {bumped}", _bump_int))

    return specs


def generate_mutants(code: str) -> list[Mutant]:
    """Generate all single-site AST mutants for a Python source string."""
    tree = ast.parse(code)
    mutants: list[Mutant] = []
    for node_id, node in enumerate(_iter_preorder(tree)):
        lineno = getattr(node, "lineno", 1)
        for label, mutator in _collect_node_mutations(node):
            mutants.append(
                Mutant(
                    index=len(mutants) + 1,
                    lineno=lineno,
                    description=label,
                    code=_apply_mutation(tree, node_id, mutator),
                )
            )
    return mutants


def evaluate_strength(
    task: Task,
    max_mutants: int = 40,
    seed: int = 0,
    min_score: float = 0.8,
    timeout: float = DEFAULT_TIMEOUT,
    isolation: str = DEFAULT_ISOLATION,
) -> StrengthResult:
    """Measure how well a task's tests kill AST mutants of its golden solution.

    Surviving mutants can include equivalent mutants (changes that do not affect
    observable behaviour), so survivors are a review guide rather than proof of
    bad tests.
    """
    if max_mutants < 1:
        raise ValueError("max_mutants must be at least 1")
    if not 0.0 <= min_score <= 1.0:
        raise ValueError("min_score must be between 0.0 and 1.0")

    golden = verify_golden(task, timeout=timeout, isolation=isolation)
    if not golden.passed:
        details = (golden.stderr or golden.stdout).strip()[-500:]
        message = f"golden solution of task '{task.id}' does not pass its own tests"
        if golden.timed_out:
            message += " (timed out)"
        if details:
            message += f"\n{details}"
        raise ValueError(message)

    mutant_timeout = min(timeout, max(2.0, 5.0 * golden.duration))
    all_mutants = generate_mutants(task.golden_solution)
    possible = len(all_mutants)

    if possible > max_mutants:
        rng = random.Random(seed)
        chosen_indices = sorted(rng.sample(range(possible), max_mutants))
        selected = [all_mutants[i] for i in chosen_indices]
    else:
        selected = all_mutants

    killed = 0
    survivors: list[Mutant] = []
    for mutant in selected:
        result = run_task(
            task,
            solution=mutant.code,
            timeout=mutant_timeout,
            isolation=isolation,
        )
        if not result.passed:
            killed += 1
        else:
            survivors.append(mutant)

    total = len(selected)
    score = 1.0 if total == 0 else killed / total
    return StrengthResult(
        task_id=task.id,
        total=total,
        killed=killed,
        score=score,
        strong=score >= min_score,
        survivors=survivors,
        possible_mutants=possible,
    )
