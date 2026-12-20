---
license: mit
language:
  - en
task_categories:
  - text-generation
tags:
  - code
  - python
  - coding-tasks
  - llm-evaluation
  - reinforcement-learning
pretty_name: TaskForge Coding Tasks
---

# TaskForge Dataset Card (Template)

> **Template notice:** This file is a local template for publishing verified, quality-checked TaskForge exports (`taskforge export tasks --out data.jsonl`). No dataset has been uploaded to Hugging Face Hub yet.

## Dataset Summary

TaskForge is a collection of self-contained Python programming tasks designed for evaluating and training coding models. Every exported row comes from a task that passed format validation, golden verification, mutation-testing strength checks, flakiness checks, reward-hacking probes, and static lint checks.

## Data Fields

Each line in the exported JSONL file contains:

- `task_id` (`string`): unique kebab-case task identifier (e.g. `cron-next-run`).
- `title` (`string`): short human-readable task title.
- `tags` (`list[string]`): topic tags and intended difficulty (`easy`, `medium`, `hard`).
- `prompt` (`string`): complete specification from `prompt.md`.
- `golden_solution` (`string`): reference implementation from `solution.py`.

## Intended Use

- Evaluating LLM solve rates with 95% Wilson confidence intervals (`taskforge calibrate`).
- Supervised fine-tuning (LoRA) and RL (`GRPO` with unit-test pass rewards) on tasks calibrated into a model's target learning band (10%–30% solve rate).

## Limitations

- Task difficulty depends on the model and reasoning budget used during calibration.
- Automated checks (mutation testing, reward-hacking probes, lint heuristics) reduce weak tests but do not replace human review.
- Executing model-generated code during evaluation or RL requires proper container/VM isolation; see `SECURITY.md`.
