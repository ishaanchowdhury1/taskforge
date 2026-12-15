# TaskForge

Create, verify and calibrate tasks for LLM agents. Then train a model on the good ones and measure whether it actually improved.

> Status: early development (v0.1 in progress). The API and task format may change.

## The problem

Training and evaluating LLM agents needs good tasks. A good task is:

- **Fair:** a human expert can solve it, and the tests really check the result.
- **Reliable:** the tests give the same answer every time.
- **Useful:** the target model solves it only some of the time (about 10-30%). A task the model always solves teaches nothing. A task it never solves gives no signal.

Checking all of this by hand does not scale. TaskForge automates it.

## What a task looks like

Every task has three parts:

1. A **prompt** that tells the model what to do
2. A **golden solution** that is known to be correct
3. A set of **tests** that decide pass or fail

## Planned pipeline

1. Validate the task format
2. Run the golden solution against the tests (the tests must pass)
3. Check for flaky tests, duplicates and answer leakage
4. Run a target model many times and measure its solve rate
5. Keep tasks in the target difficulty range
6. Fine-tune a model on the kept tasks (LoRA, then RL with test results as the reward)
7. Report before and after results with statistics

## Roadmap

- [ ] v0.1: task format, Python runner, solve-rate calibration, command line tool
- [ ] v0.2: quality checks, sandboxed runner in Rust
- [ ] v0.3: LangGraph author and reviewer agents, FastAPI service, MCP server
- [ ] v0.4: LoRA and GRPO training with a before/after report
- [ ] v1.0: dashboard, live demo, Hugging Face release

## License

MIT
