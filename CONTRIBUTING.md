# Contributing to TaskForge

Thank you for helping improve TaskForge!

## Development Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,api,mcp,agents]"
```

If you only want to work on the core CLI and tasks without optional service/agent extras:

```bash
pip install -e ".[dev]"
```

## Task Structure

Each task lives in its own folder under `tasks/<task-id>/`:

- `task.json`: metadata with `"title"` and `"tags"` (include the intended difficulty level: `"easy"`, `"medium"`, or `"hard"`).
- `prompt.md`: unambiguous specification of the function or class to implement.
- `solution.py`: the golden solution.
- `test_solution.py`: deterministic pytest tests importing from `solution`.

### Task Fairness Rules

1. **Every tested rule must be stated in `prompt.md`.** Do not hide edge cases or error-handling conventions in tests without stating them in the prompt.
2. **Keep tests deterministic.** Use fixed inputs and fake clocks; never depend on wall-clock time, randomness, or network access.
3. **Keep golden solutions fast.** Every task's test suite should pass in well under 1 second.

## Quality Checks Before Opening a Pull Request

Run the full test suite and every TaskForge quality check locally:

```bash
python -m pytest -q
taskforge verify tasks
taskforge strength tasks --min-score 0.8
taskforge flaky tasks --runs 3
taskforge hacks tasks
taskforge lint tasks
```

Notes:
- Never commit API keys or secrets.
- Do not run `taskforge calibrate` or `taskforge author` against untrusted model code on a machine with private files; use fake servers/models in tests and run real calibration via GitHub Actions.
