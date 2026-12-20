# TaskForge

Create, verify and calibrate tasks for LLM agents. Then train a model on the good ones and measure whether it actually improved.

**Status:** v0.2 is done (quality checks, 8 tasks, Python API, FastAPI service, MCP server, LangGraph author/reviewer, export, training scripts, static dashboard). The API and task format may still change.

## The problem

Training and evaluating LLM agents needs good tasks. A good task is:

- **Fair:** a human expert can solve it, and the tests really check the result.
- **Reliable:** the tests give the same answer every time.
- **Useful:** the target model solves it only some of the time (about 10-30%). A task the model always solves teaches nothing. A task it never solves gives no signal.

Checking all of this by hand does not scale. TaskForge automates it.

## Architecture

```mermaid
flowchart LR
  Tasks["tasks/ folder<br/>(task.json, prompt.md, solution.py, test_solution.py)"] --> Checks["Quality Checks<br/>verify · strength · flaky · hacks · lint"]
  Author["taskforge author<br/>(LangGraph Author/Reviewer)"] --> Checks
  Checks --> Calibrate["taskforge calibrate<br/>(95% Wilson CI, --json)"]
  Calibrate --> Dashboard["docs/ Static Dashboard<br/>(GitHub Pages)"]
  Checks --> Export["taskforge export<br/>(--only-in-range -> JSONL)"]
  Calibrate --> Export
  Export --> Train["training/<br/>(LoRA SFT · GRPO · Before/After Eval)"]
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

Model `openai/gpt-oss-20b` on Groq's free tier, 10 attempts per task, temperature 0.8, low reasoning effort. Run on 17 December 2026 (commit `00dba11`).

| Task | Intended level | Solved | 95% interval | Verdict |
|---|---|---|---|---|
| `is-palindrome` | easy | 10/10 | 72%-100% | too_easy |
| `merge-intervals` | medium | 10/10 | 72%-100% | too_easy |
| `ttl-lru-cache` | hard | 7/10 | 40%-89% | too_easy |
| `cron-next-run` | hard | 1/10 (3 timeouts) | 2%-40% | in_range |

What this shows, and what it does not:

- The tool separates tasks by difficulty: from always solved to about one in ten.
- Ten attempts is few. The intervals are wide, and the `in_range` label for `cron-next-run` only means the point estimate is 10%. Its interval reaches from 2% to 40%, so read it as "probably hard", not as proven.
- These numbers are for one model with one setting. A different model or reasoning effort gives different results.
- The tests that `cron-next-run` fails most often check rules that the prompt states clearly (Sunday is 0, `*/10` starts at 1 for day-of-month, `*/2` counts as restricted). The failures look like model mistakes, not an unfair task.

### A bug that calibration helped find

An earlier run reported `cron-next-run` at 0/10. The saved attempts showed why: every `solution.py` was empty. The model is a reasoning model, and on a hard task it used its whole budget thinking and sent back no answer. TaskForge then ran an empty file and counted it as a failure. The solver now limits the answer length, can ask the model to think less, and asks again when a reply is empty. Without saving and reading the attempts, that 0% would have looked like a very hard task.

## Limitations

- **Not a sandbox:** `taskforge.runner.run_task` runs code in a local subprocess without OS/kernel isolation; a deliberately malicious solution could still inspect host files or forge pass markers (see [SECURITY.md](SECURITY.md)).
- **Heuristic quality checks:** `strength` can surface harmless equivalent mutants, and `lint` heuristics can miss semantic issues or flag valid edge-case patterns.
- **No measured training run yet:** the `training/` scripts and notebook are smoke-tested on CPU with fake solvers; no GPU fine-tuning improvement has been measured yet.
- **Model-dependent calibration:** solve rates and intervals depend on the specific model, prompt, temperature, and reasoning-effort budget.

## Roadmap

- [x] v0.1: task format, Python runner, solve-rate calibration, command line tool
- [x] v0.2: quality checks (`strength`, `flaky`, `hacks`, `lint`), confidence-aware verdicts, 8 benchmark tasks
- [ ] v0.2+: sandboxed runner in Rust
- [x] v0.3: LangGraph author and reviewer agents, FastAPI service, MCP server
- [x] v0.4 (pipeline): JSONL export, LoRA SFT, GRPO training, and Wilson-interval eval scripts (GPU results not yet measured)
- [x] v1.0 (dashboard & packaging): static dashboard in `docs/`, GitHub Pages workflow, dataset card template
- [ ] v1.0: live demo, Hugging Face dataset upload, measured before/after training results

## License

MIT
