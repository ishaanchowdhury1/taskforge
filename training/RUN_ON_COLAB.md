# Running the TaskForge Training Pipeline on Google Colab

**Status:** No training run has been executed yet, and no training result or solve-rate improvement has been measured.

This guide walks through running [`colab_pipeline.ipynb`](colab_pipeline.ipynb) on a free Google Colab T4 GPU (16 GB VRAM).

## Step-by-step instructions

1. **Open Google Colab:** Go to [https://colab.research.google.com/](https://colab.research.google.com/).
2. **Open the notebook:**
   - Either select the **GitHub** tab in the Colab dialog, enter `ishaanchowdhury1/taskforge`, and click `training/colab_pipeline.ipynb`,
   - Or click **File -> Upload notebook** and upload `training/colab_pipeline.ipynb`.
3. **Switch to a T4 GPU runtime:**
   - In the top menu click **Runtime -> Change runtime type**.
   - Under **Hardware accelerator**, choose **T4 GPU**.
   - Click **Save**.
4. **Check runtime safety:** GRPO rollouts and before/after evaluation run model-generated Python code via `taskforge.runner.run_task`. Use a fresh Colab runtime with no private Google Drive mounts, secrets, or API keys attached.
5. **Run Cell 1 (Install & clone):** Installs `taskforge` from GitHub along with `transformers`, `peft`, `trl`, `datasets`, and `accelerate`, then clones the repository into `taskforge/`. (~1–2 minutes)
6. **Run Cell 2 (Split & export data):** Copies held-out tasks (`json-patch`, `task-scheduler`) into `outputs/tasks_heldout` and the remaining tasks into `outputs/tasks_train`, then runs `taskforge export outputs/tasks_train --out outputs/train.jsonl`. If you have a saved `calibration.json` for `Qwen/Qwen2.5-0.5B-Instruct`, add `--only-in-range calibration.json` to train only on tasks in the 10–30% band. (<1 minute)
7. **Run Cell 3 (LoRA SFT):** Runs `python -m training.sft_lora` on `outputs/train.jsonl` starting from `Qwen/Qwen2.5-0.5B-Instruct` (`batch_size=1`, `grad_accum=4`, `fp16`). Saves the adapter to `outputs/sft-lora/`. (~2–5 minutes)
8. **Run Cell 4 (GRPO with pytest reward):** Runs `python -m training.grpo_train` on `outputs/tasks_train` starting from `outputs/sft-lora/`, scoring completions (`1.0` pass / `0.0` fail) via `taskforge.runner.run_task`. Saves the checkpoint to `outputs/grpo-lora/`. (~10–20 minutes)
9. **Run Cell 5 (Before/after held-out evaluation):** Runs `python -m training.eval_before_after` on `outputs/tasks_heldout` using the same `--attempts 10` for both the baseline `Qwen/Qwen2.5-0.5B-Instruct` and `outputs/grpo-lora/`. Saves JSON results to `outputs/eval_comparison.json`. (~5–10 minutes)

Approximate total runtime on a free T4 GPU: **20–35 minutes** (depending on generation length and model download speed).

## Where outputs are saved

Inside the Colab workspace under `taskforge/outputs/`:

- `outputs/train.jsonl` — exported SFT training pairs
- `outputs/sft-lora/` — LoRA SFT adapter checkpoint
- `outputs/grpo-lora/` — GRPO LoRA adapter checkpoint
- `outputs/eval_comparison.json` — full JSON report of before/after calibration metrics

Open the **Files** folder icon on the left sidebar in Colab to inspect or download `outputs/eval_comparison.json`.

## How to read the before/after numbers

`eval_before_after.py` prints one row per held-out task:

```text
Task | Before (95% CI) | After (95% CI) | Delta
```

- Compare both the solve rate (`passes/attempts`) and the **95% Wilson confidence intervals**.
- With `10` attempts per task, intervals are wide (for example `2/10` spans `6%–51%`). Do not treat small positive deltas with overlapping intervals as conclusive proof; re-run with larger `--attempts` (such as `30` or `50`) or additional held-out tasks to narrow the intervals.
