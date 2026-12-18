# TaskForge

Create, verify and calibrate tasks for LLM agents. Then train a model on the good ones and measure whether it actually improved.

**Status:** v0.1 is done (task format, runner, calibration, command line tool). The API and task format may still change.

## The problem

Training and evaluating LLM agents needs good tasks. A good task is:

- **Fair:** a human expert can solve it, and the tests really check the result.
- **Reliable:** the tests give the same answer every time.
- **Useful:** the target model solves it only some of the time (about 10-30%). A task the model always solves teaches nothing. A task it never solves gives no signal.

Checking all of this by hand does not scale. TaskForge automates it.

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

```
pip install -e .

# check that every golden solution passes its tests
taskforge verify tasks

# measure how often a model solves each task
export TASKFORGE_API_KEY=...        # any OpenAI-compatible API
taskforge calibrate tasks \
  --model openai/gpt-oss-20b \
  --base-url https://api.groq.com/openai/v1 \
  --reasoning-effort low \
  --attempts 10 \
  --save-attempts attempts
```

For each task, `calibrate` runs the model several times and reports the solve rate with a 95% Wilson confidence interval, a verdict (`too_hard` below 10%, `in_range` 10-30%, `too_easy` above 30%), and the tests that failed most often. `--save-attempts` keeps every attempt's code and test output so a reviewer can check why a task fails.

The repository also has a manual GitHub Actions workflow (`calibrate`) that runs this with a repository secret and shows the report in the run summary.

**Warning:** calibration runs code written by a model. The runner is not a real sandbox yet (a Rust sandbox is planned). Only run it on a throwaway machine such as GitHub Actions. Secret-looking environment variables are removed before model code runs.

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

## Planned pipeline

1. Validate the task format
2. Run the golden solution against the tests (the tests must pass)
3. Check for flaky tests, weak tests, duplicates and answer leakage
4. Run a target model many times and measure its solve rate
5. Keep tasks in the target difficulty range
6. Fine-tune a model on the kept tasks (LoRA, then RL with test results as the reward)
7. Report before and after results with statistics

## Roadmap

- [x] v0.1: task format, Python runner, solve-rate calibration, command line tool
- [ ] v0.2: quality checks (test strength, flaky tests, reward hacking), verdicts that account for the confidence interval, sandboxed runner in Rust
- [ ] v0.3: LangGraph author and reviewer agents, FastAPI service, MCP server
- [ ] v0.4: LoRA and GRPO training with a before/after report
- [ ] v1.0: dashboard, live demo, Hugging Face release

## License

MIT
