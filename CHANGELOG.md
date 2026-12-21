# Changelog

All notable changes to TaskForge are documented in this file.

## [0.2.2] - 2026-12-21

### Added
- **Tasks:**
  - Added `csv-parser` [medium] (RFC 4180 CSV parser with strict quoting validation).
  - Added `text-justify` [medium] (greedy full-justified word wrapping).
- **Training Docs:** Added `training/RUN_ON_COLAB.md` with step-by-step T4 GPU Colab instructions.

### Fixed
- **Training & Notebook:**
  - Fixed `training/colab_pipeline.ipynb` to install directly from GitHub (`git+https://github.com/ishaanchowdhury1/taskforge.git`), split held-out tasks cleanly into `outputs/tasks_heldout`, and pass `nbformat` v4.5 validation cleanly.
  - Updated `training/grpo_train.py` to merge SFT LoRA adapters before attaching GRPO LoRA weights, and updated `training/eval_before_after.py` generation flags and empty-directory handling.
- **GitHub Pages & Metadata:** Enabled GitHub Pages dashboard (`https://ishaanchowdhury1.github.io/taskforge/`) and set repository website, description, and topics.

## [0.2.1] - 2026-12-21

### Changed
- **Task prompts & calibration diagnosis:**
  - Clarified space-only separators, banned non-space whitespace, disallowed empty/space-only specs, and added invalid-operator example (`==`) in `tasks/semver-sort/prompt.md`.
  - Audited all saved run #9 attempt files and failure logs across `spreadsheet-eval`, `json-patch`, `semver-sort`, and `cron-next-run` in `docs/calibration-diagnosis.md`.
  - Updated `README.md` First results with run #9 numbers, interval interpretation, and fairness-bug notes.
- **CI & runner isolation:**
  - Updated GitHub Actions workflows to current major versions (`checkout@v7`, `setup-python@v7`, `upload-artifact@v7`, `configure-pages@v6`, `upload-pages-artifact@v5`, `deploy-pages@v5`).
  - Added optional Docker container isolation (`taskforge.container`, `--isolation container` on `verify`, `calibrate`, `strength`, `hacks`, `flaky`, plus `Dockerfile.runner`) and updated `SECURITY.md` and `README.md`.
- **Docs & Dashboard:**
  - Updated `docs/sample-calibration.json` and `docs/index.html` to display real data from calibration run #9 (`openai/gpt-oss-20b`, 20 Dec 2026, 10 attempts per task).
  - Polished `README.md` with CI/license/Python badges, Quick start, full CLI examples, and current roadmap/diagram status.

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
