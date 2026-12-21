# TaskForge

[![tests](https://github.com/ishaanchowdhury1/taskforge/actions/workflows/tests.yml/badge.svg)](https://github.com/ishaanchowdhury1/taskforge/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](pyproject.toml)

Create, verify and calibrate tasks for LLM agents. Then train a model on the good ones and measure whether it actually improved.

**Status:** v0.2.2 is released (quality checks, optional Docker container isolation, 10 tasks, Python API, FastAPI service, MCP server, LangGraph author/reviewer, export, training scripts, live static dashboard). The API and task format may still change.

## Quick start

```bash
pip install -e .
taskforge verify tasks/is-palindrome

# run all quality checks across all bundled tasks
taskforge verify tasks
taskforge strength tasks --min-score 0.8
taskforge flaky tasks --runs 3
taskforge hacks tasks
taskforge lint tasks
```

## The problem

Training and evaluating LLM agents needs good tasks. A good task is:

- **Fair:** a human expert can solve it, and the tests really check the result.
- **Reliable:** the tests give the same answer every time.
- **Useful:** the target model solves it only some of the time (about 10-30%). A task the model always solves teaches nothing. A task it never solves gives no signal.

Checking all of this by hand does not scale. TaskForge automates it.

## Architecture

```mermaid
flowchart LR
  Tasks["tasks/ folder<br/>(task.json, prompt.md, solution.py, test_solution.py)"] --> Runner["Runner<br/>--isolation process | container (optional)"]
  Runner --> Checks["Quality Checks<br/>verify · strength · flaky · hacks · lint"]
  Author["taskforge author<br/>(LangGraph Author/Reviewer)"] --> Checks
  Checks --> Calibrate["taskforge calibrate<br/>(95% Wilson CI, --json)"]
  Calibrate --> Dashboard["docs/ Static Dashboard<br/>(GitHub Pages)"]
  Checks --> Export["taskforge export<br/>(--only-in-range -> JSONL)"]
  Calibrate --> Export
  Export --> Train["training/<br/>(LoRA SFT · GRPO · Eval — GPU run unmeasured)"]
  Checks --> Services["Optional Services<br/>FastAPI (api) · MCP Server (mcp)"]
```

## What a task looks like

Every task is a folder:

```
tasks/cron-next-run/
  task.json          # id, title, tags
  prompt.md          # what the model is asked to do
  solution.py        # the golden solution (known to be correct)
  test_solution.py   # pytest tests that decide pass or fail
```

The golden solution must pass its own tests. `taskforge verify` checks that, and CI runs it on every pull request.

Bundled tasks (`tasks/`):
- Easy: `is-palindrome`
- Medium: `merge-intervals`, `task-scheduler`, `semver-sort`, `csv-parser`, `text-justify`
- Hard: `ttl-lru-cache`, `json-patch`, `spreadsheet-eval`, `cron-next-run`

## Usage

Install the core package (or add optional extras `api`, `mcp`, `agents`, `train`):

```bash
pip install -e .
```

### Quality checks

```bash
# check that every golden solution passes its tests
taskforge verify tasks

# mutation testing on golden solutions (kills >= 80% by default)
taskforge strength tasks --max-mutants 40 --seed 0 --min-score 0.8

# detect non-determinism and test-order dependence
taskforge flaky tasks --runs 5

# test against trivial reward-hacking solutions (empty, None, True, [], '', SystemExit, os._exit)
taskforge hacks tasks

# check for near-duplicate prompts, answer leakage, and single-input tests
taskforge lint tasks

# optional: run tests inside an isolated Docker container (build runner image once first)
docker build -f Dockerfile.runner -t taskforge-runner .
taskforge verify tasks --isolation container
```

### Calibration and authoring

```bash
# measure how often a model solves each task (writes optional JSON report for dashboard/export)
export TASKFORGE_API_KEY=...        # any OpenAI-compatible API
taskforge calibrate tasks \
  --model openai/gpt-oss-20b \
  --base-url https://api.groq.com/openai/v1 \
  --reasoning-effort low \
  --attempts 10 \
  --max-attempts 20 \
  --save-attempts attempts \
  --json calibration.json

# draft and review a new task with LangGraph author/reviewer agents (pip install -e ".[agents]")
taskforge author "Parse and evaluate cron expressions" --out tasks_new/ --model openai/gpt-oss-20b
```

For each task, `calibrate` runs the model several times and reports the solve rate with a 95% Wilson confidence interval, a verdict (`too_hard` below 10%, `in_range` 10-30%, `too_easy` above 30%), whether the interval is confident (`not sure yet` if it crosses a band boundary), and the tests that failed most often. `--save-attempts` keeps every attempt's code and test output so a reviewer can check why a task fails.

The repository also has a manual GitHub Actions workflow (`calibrate`) that runs this with a repository secret and shows the report in the run summary.

### Exporting training data and fine-tuning

```bash
# export prompt and golden solution JSONL for tasks that pass all quality checks
taskforge export tasks --out data.jsonl

# or export only tasks marked in_range in a saved calibration JSON
taskforge export tasks --out data.jsonl --only-in-range calibration.json
```

See [training/README.md](training/README.md) for the LoRA SFT, GRPO (`run_task` reward), and before/after evaluation scripts (`pip install -e ".[train]"`). No training run has been measured yet.

### FastAPI service

```bash
pip install -e ".[api]"
uvicorn taskforge.api:app --host 127.0.0.1 --port 8000
```

Exposes `GET /health`, `POST /verify`, and `POST /strength`, rejecting request bodies larger than 200 KB and making no model calls. See `Dockerfile` and [SECURITY.md](SECURITY.md) — any public deployment must run inside an isolated container with `--network=none`, `--read-only`, and no secrets.

**Warning:** calibration, `author`, and `grpo_train` execute code written by a model. The runner is not a real sandbox yet (see [SECURITY.md](SECURITY.md)). Only run them on a throwaway machine or isolated container. Secret-looking environment variables are removed before model code runs.

## Python API

```python
from taskforge import (
    check_flaky,
    check_hacks,
    evaluate_strength,
    lint_tasks,
    load_task,
    verify_golden,
)

task = load_task("tasks/is-palindrome")
assert verify_golden(task).passed
assert evaluate_strength(task, min_score=0.8).strong
assert not check_flaky(task, runs=2).flaky
assert check_hacks(task).clean
assert lint_tasks([task]).clean
```

## MCP server

TaskForge ships an optional MCP server (`pip install -e ".[mcp]"`) exposing `verify_task`, `strength_score`, and `lint_tasks` over stdio so an AI assistant can check tasks it writes.

Add it to an MCP client configuration (such as Claude Desktop or Cursor):

```json
{
  "mcpServers": {
    "taskforge": {
      "command": "python",
      "args": ["-m", "taskforge.mcp_server"]
    }
  }
}
```

## First results

Model `openai/gpt-oss-20b` on Groq's free tier, 10 attempts per task, temperature 0.8, low reasoning effort. Run #9 on 20 December 2026 (commit `c7ac646`).

| Task | Intended level | Solved | 95% interval | Verdict |
|---|---|---|---|---|
| `is-palindrome` | easy | 10/10 | 72%-100% | too_easy |
| `merge-intervals` | medium | 10/10 | 72%-100% | too_easy |
| `ttl-lru-cache` | hard | 10/10 | 72%-100% | too_easy |
| `task-scheduler` | medium | 7/10 | 40%-89% | too_easy |
| `semver-sort` | medium | 0/10 | 0%-28% | too_hard (not sure yet) |
| `json-patch` | hard | 2/10 | 6%-51% | in_range (not sure yet) |
| `spreadsheet-eval` | hard | 0/10 | 0%-28% | too_hard (not sure yet) |
| `cron-next-run` | hard | 0/10 (4 timeouts) | 0%-28% | too_hard (not sure yet) |
| `csv-parser` | medium | not measured yet | not measured yet | not measured yet |
| `text-justify` | medium | not measured yet | not measured yet | not measured yet |

What this shows, and what it does not:

- The tool separates tasks by difficulty, from always solved to never solved.
- 4 of 8 tasks are `too_easy` for this model, 3 are `too_hard`, and 1 is `in_range`. Ten attempts is few; four rows are marked `not sure yet`, so read them as rough.
- Between run #7 (17 Dec) and run #9: `ttl-lru-cache` went `7/10` -> `10/10` and `cron-next-run` went `1/10` -> `0/10` with the same model and settings. That is the noise of 10 attempts, and it is why the tool reports intervals.
- `semver-sort` was measured BEFORE PR #36 clarified its whitespace, empty-spec, and operator rules in `prompt.md`, so its row above needs a re-run.

### A bug that calibration helped find

An earlier run reported `cron-next-run` at 0/10. The saved attempts showed why: every `solution.py` was empty. The model is a reasoning model, and on a hard task it used its whole budget thinking and sent back no answer. TaskForge then ran an empty file and counted it as a failure. The solver now limits the answer length, can ask the model to think less, and asks again when a reply is empty. Without saving and reading the attempts, that 0% would have looked like a very hard task.

### A fairness bug that calibration helped find

In run #9, `semver-sort` failed `test_invalid_specs_raise[1.0.0\t2.0.0]` in 10 of 10 attempts because `prompt.md` said clauses are separated by ASCII spaces without explicitly banning tabs or non-space whitespace elsewhere, so solutions used `str.split()`. The prompt was clarified in PR #36 to require the space character only and forbid other whitespace. For all other failing tests across `spreadsheet-eval`, `json-patch`, and `cron-next-run`, reading the saved attempts showed model bugs or slow minute-by-minute searches on rules already stated in each prompt (see [docs/calibration-diagnosis.md](docs/calibration-diagnosis.md)).

## Limitations

- **Default runner vs. container isolation (optional):** By default (`--isolation process`), `taskforge.runner.run_task` executes code in a local subprocess without OS isolation; a deliberately malicious solution could inspect host files or forge pass markers. Passing `--isolation container` runs pytest inside a locked-down Docker container (default image `taskforge-runner`, built with `docker build -f Dockerfile.runner -t taskforge-runner .`), which is much stronger than the default runner, though it has not had a security audit. A real Rust sandbox remains planned (see [SECURITY.md](SECURITY.md)).
- **Heuristic quality checks:** `strength` can surface harmless equivalent mutants, and `lint` heuristics can miss semantic issues or flag valid edge-case patterns.
- **No measured training run yet:** the `training/` scripts and notebook are smoke-tested on CPU with fake solvers; no GPU fine-tuning improvement has been measured yet.
- **Model-dependent calibration:** solve rates and intervals depend on the specific model, prompt, temperature, and reasoning-effort budget.

## Roadmap

- [x] v0.1: task format, Python runner, solve-rate calibration, command line tool
- [x] v0.2: quality checks (`strength`, `flaky`, `hacks`, `lint`), confidence-aware verdicts, 8 benchmark tasks
- [x] v0.2.1: optional Docker container isolation (`--isolation container`), calibration failure diagnosis, run #9 dashboard data
- [x] v0.2.2: `csv-parser` and `text-justify` medium tasks, Colab notebook fixes and `RUN_ON_COLAB.md`, live GitHub Pages dashboard
- [ ] v0.2+: sandboxed runner in Rust (planned)
- [x] v0.3: LangGraph author and reviewer agents, FastAPI service, MCP server
- [x] v0.4 (pipeline): JSONL export, LoRA SFT, GRPO training, and Wilson-interval eval scripts (GPU results not yet measured)
- [x] v1.0 (dashboard & packaging): static dashboard in `docs/`, live GitHub Pages deployment, dataset card template
- [ ] v1.0: Hugging Face dataset upload, measured before/after GPU training results

## License

MIT
