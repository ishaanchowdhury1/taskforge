"""Before/after evaluation on held-out tasks with 95% Wilson confidence intervals."""

import argparse
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from taskforge.calibrate import CalibrationResult, Solver, calibrate
from taskforge.loader import find_task_folders, load_task
from taskforge.model import build_messages, extract_code
from taskforge.runner import DEFAULT_TIMEOUT
from taskforge.schema import Task


@dataclass(frozen=True)
class TaskComparison:
    """Before/after solve-rate metrics for a single held-out task."""

    task_id: str
    before: CalibrationResult
    after: CalibrationResult
    delta_solve_rate: float


def compare_solvers(
    tasks: Sequence[Task],
    before_solver: Solver,
    after_solver: Solver,
    *,
    attempts: int = 10,
    timeout: float = DEFAULT_TIMEOUT,
) -> list[TaskComparison]:
    """Run ``calibrate`` for before and after solvers on every held-out task."""
    comparisons: list[TaskComparison] = []
    for task in tasks:
        before_res = calibrate(task, before_solver, attempts=attempts, timeout=timeout)
        after_res = calibrate(task, after_solver, attempts=attempts, timeout=timeout)
        comparisons.append(
            TaskComparison(
                task_id=task.id,
                before=before_res,
                after=after_res,
                delta_solve_rate=after_res.solve_rate - before_res.solve_rate,
            )
        )
    return comparisons


def make_hf_solver(
    model_path: str,
    *,
    temperature: float = 0.8,
    max_new_tokens: int = 512,
) -> Solver:
    """Create a TaskForge Solver backed by a local Hugging Face / PEFT model."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model_path)
    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
        device_map="auto" if torch.cuda.is_available() else None,
    )
    model.eval()

    def solver(task: Task) -> str:
        messages = build_messages(task)
        prompt_text = tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )
        inputs = tokenizer(prompt_text, return_tensors="pt").to(model.device)
        gen_kwargs: dict[str, Any] = {
            "max_new_tokens": max_new_tokens,
            "do_sample": temperature > 0.0,
            "pad_token_id": tokenizer.eos_token_id,
        }
        if temperature > 0.0:
            gen_kwargs["temperature"] = temperature
        with torch.no_grad():
            outputs = model.generate(**inputs, **gen_kwargs)
        generated = outputs[0][inputs["input_ids"].shape[1] :]
        reply = tokenizer.decode(generated, skip_special_tokens=True)
        return extract_code(reply)

    return solver


def format_comparison_table(comparisons: Sequence[TaskComparison]) -> str:
    """Format before/after solve rates and 95% Wilson intervals as plain text."""
    lines = ["Task | Before (95% CI) | After (95% CI) | Delta"]
    lines.append("---|---|---|---")
    for item in comparisons:
        b = item.before
        a = item.after
        before_str = f"{b.passes}/{b.attempts} = {b.solve_rate:.0%} ({b.ci_low:.0%}-{b.ci_high:.0%})"
        after_str = f"{a.passes}/{a.attempts} = {a.solve_rate:.0%} ({a.ci_low:.0%}-{a.ci_high:.0%})"
        lines.append(f"{item.task_id} | {before_str} | {after_str} | {item.delta_solve_rate:+.0%}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Before/after TaskForge model evaluation.")
    parser.add_argument("--tasks", required=True, help="folder of held-out tasks")
    parser.add_argument("--before-model", required=True, help="baseline HF model path or ID")
    parser.add_argument("--after-model", required=True, help="fine-tuned HF model path or ID")
    parser.add_argument("--attempts", type=int, default=10)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    parser.add_argument("--json", help="optional path to write JSON comparison report")
    args = parser.parse_args(argv)

    folders = find_task_folders(args.tasks)
    if not folders:
        print(f"error: no tasks found in {args.tasks}")
        return 2
    tasks = [load_task(folder) for folder in folders]
    before_solver = make_hf_solver(args.before_model)
    after_solver = make_hf_solver(args.after_model)
    comparisons = compare_solvers(
        tasks,
        before_solver,
        after_solver,
        attempts=args.attempts,
        timeout=args.timeout,
    )
    print(format_comparison_table(comparisons))

    if args.json:
        payload: dict[str, Any] = {
            "before_model": args.before_model,
            "after_model": args.after_model,
            "attempts": args.attempts,
            "comparisons": [asdict(item) for item in comparisons],
        }
        out_path = Path(args.json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
