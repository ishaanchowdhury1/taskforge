# Changelog

All notable changes to TaskForge are documented in this file.

## [0.2.0] - 2026-12-20

### Added
- **Quality checks:**
  - `taskforge strength` (`taskforge.mutation`): AST mutation testing with seeded sampling and tighter mutant timeouts.
  - `taskforge flaky` (`taskforge.flaky`): repeated-run and reversed-order test checking.
  - `taskforge hacks` (`taskforge.hacks`): reward-hacking probes plus JUnit XML / pass-count verification in `taskforge.runner`.
  - `taskforge lint` (`taskforge.lint`): prompt duplicate detection, solution leakage checks, and single-input test detection.
- **Tasks:** Added 4 new tasks (`semver-sort` [medium], `task-scheduler` [medium], `spreadsheet-eval` [hard], `json-patch` [hard]) and strengthened `cron-next-run` tests and prompt fairness.
- **Python API & Services:**
  - Expanded public exports in `taskforge.__init__`.
  - Optional `[api]` FastAPI service (`taskforge.api`) with `/health`, `/verify`, `/strength`, 200 KB request size limit, and non-root `Dockerfile`.
  - Optional `[mcp]` server (`taskforge.mcp_server`) exposing `verify_task`, `strength_score`, and `lint_tasks`.
  - Optional `[agents]` LangGraph author/checker/reviewer workflow and `taskforge author` command.
- **Export, Training, Dashboard, & Packaging:**
  - `taskforge calibrate --json` report export and `taskforge export` JSONL command.
  - Optional `[train]` scripts and Colab/Kaggle notebook in `training/` (LoRA SFT, GRPO with `run_task` reward, Wilson-interval before/after evaluation).
  - Static calibration dashboard in `docs/` with sample JSON and GitHub Pages workflow.
  - Packaging metadata, `CONTRIBUTING.md`, `SECURITY.md`, issue template, and Hugging Face dataset card template.

## [0.1.0] - 2026-12-17

### Added
- Initial task format (`task.json`, `prompt.md`, `solution.py`, `test_solution.py`), subprocess runner, solve-rate calibration with 95% Wilson confidence intervals, adaptive attempts, CLI (`verify`, `calibrate`), and 4 starter tasks.
