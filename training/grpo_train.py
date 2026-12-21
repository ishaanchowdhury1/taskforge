"""GRPO reinforcement learning script using TaskForge's pytest runner as the reward.

Each sampled completion is extracted with ``taskforge.model.extract_code`` and
executed against the task's tests via ``taskforge.runner.run_task``. Passing
all tests yields reward ``1.0``; failing or timing out yields ``0.0``.

Warning: this executes model-generated code. Run only in an isolated Colab/Kaggle
or container environment with no private files or secrets.
"""

import argparse
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from taskforge.model import extract_code
from taskforge.runner import DEFAULT_TIMEOUT, run_task
from taskforge.schema import Task
from training.data import build_grpo_prompts, load_tasks_by_id

DEFAULT_MODEL = "Qwen/Qwen2.5-0.5B-Instruct"


def _completion_to_text(completion: Any) -> str:
    if isinstance(completion, str):
        return completion
    if isinstance(completion, list) and completion:
        last = completion[-1]
        if isinstance(last, dict):
            return str(last.get("content", ""))
    return str(completion)


def compute_task_rewards(
    completions: Sequence[Any],
    task_id: Sequence[str],
    tasks_by_id: Mapping[str, Task],
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> list[float]:
    """Score each model completion with 1.0 if ``run_task`` passes, else 0.0."""
    rewards: list[float] = []
    for completion, tid in zip(completions, task_id):
        task = tasks_by_id.get(tid)
        if task is None:
            rewards.append(0.0)
            continue
        code = extract_code(_completion_to_text(completion))
        if not code.strip():
            rewards.append(0.0)
            continue
        result = run_task(task, solution=code, timeout=timeout)
        rewards.append(1.0 if result.passed else 0.0)
    return rewards


def train_grpo(
    tasks_dir: str | Path,
    output_dir: str | Path,
    *,
    model_name: str = DEFAULT_MODEL,
    epochs: int = 1,
    num_generations: int = 4,
    max_completion_length: int = 1024,
    timeout: float = DEFAULT_TIMEOUT,
) -> Path:
    """Run GRPO with ``trl.GRPOTrainer`` using TaskForge test execution as reward."""
    import torch
    from datasets import Dataset
    from peft import AutoPeftModelForCausalLM, LoraConfig
    from transformers import AutoTokenizer
    from trl import GRPOConfig, GRPOTrainer

    tasks_by_id = load_tasks_by_id(tasks_dir)
    rows = build_grpo_prompts(tasks_dir)
    if not rows:
        raise ValueError(f"no tasks found in {tasks_dir}")
    dataset = Dataset.from_list(rows)

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    def reward_func(completions: list[Any], task_id: list[str], **kwargs: Any) -> list[float]:
        return compute_task_rewards(completions, task_id, tasks_by_id, timeout=timeout)

    model_input: Any = model_name
    if (Path(model_name) / "adapter_config.json").is_file():
        peft_model = AutoPeftModelForCausalLM.from_pretrained(
            model_name,
            torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
        )
        model_input = peft_model.merge_and_unload()

    peft_config = LoraConfig(
        r=8,
        lora_alpha=16,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    )

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    args = GRPOConfig(
        output_dir=str(out_path),
        num_train_epochs=epochs,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=4,
        num_generations=num_generations,
        max_completion_length=max_completion_length,
        fp16=torch.cuda.is_available(),
        logging_steps=1,
        report_to="none",
    )

    trainer = GRPOTrainer(
        model=model_input,
        reward_funcs=reward_func,
        args=args,
        train_dataset=dataset,
        processing_class=tokenizer,
        peft_config=peft_config,
    )
    trainer.train()
    trainer.save_model(str(out_path))
    tokenizer.save_pretrained(str(out_path))
    return out_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GRPO RL with TaskForge pytest rewards.")
    parser.add_argument("--tasks", default="tasks", help="folder of TaskForge tasks")
    parser.add_argument("--out", default="outputs/grpo-lora", help="checkpoint output directory")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="base model or SFT checkpoint path")
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--num-generations", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    args = parser.parse_args(argv)

    saved = train_grpo(
        args.tasks,
        args.out,
        model_name=args.model,
        epochs=args.epochs,
        num_generations=args.num_generations,
        timeout=args.timeout,
    )
    print(f"Saved GRPO checkpoint to {saved}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
