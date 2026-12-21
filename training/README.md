# Training Pipeline

This folder contains LoRA supervised fine-tuning (SFT), GRPO reinforcement learning, and before/after evaluation scripts built on `transformers`, `peft`, and `trl`.

**Measurement status:** No training run has been executed and **no training result has been measured yet**. Only the data loader, GRPO pytest reward function, and Wilson-interval comparison harness have been smoke-tested on CPU with tiny fake solvers.

## Setup (Colab or Kaggle GPU)

Install TaskForge with the optional `[train]` dependencies:

```bash
pip install -e ".[train]"
```

The default base model is `Qwen/Qwen2.5-0.5B-Instruct` with `batch_size=1`, `grad_accum=4`, and `fp16` on CUDA so it fits on a free 16 GB T4 GPU.

## Scripts

1. **Export quality-checked training data**:
   ```bash
   taskforge export tasks --out outputs/train.jsonl
   # Or restrict to tasks marked in_range in a calibration report:
   taskforge export tasks --out outputs/train.jsonl --only-in-range calibration.json
   ```
2. **LoRA SFT** ([`sft_lora.py`](sft_lora.py)):
   ```bash
   python -m training.sft_lora --data outputs/train.jsonl --out outputs/sft-lora
   ```
3. **GRPO with pytest reward** ([`grpo_train.py`](grpo_train.py)):
   Uses `taskforge.runner.run_task` as the binary reward (`1.0` when all tests pass, `0.0` otherwise):
   ```bash
   python -m training.grpo_train --tasks tasks --model outputs/sft-lora --out outputs/grpo-lora
   ```
4. **Before/after held-out evaluation** ([`eval_before_after.py`](eval_before_after.py)):
   Reports solve rates with 95% Wilson confidence intervals (`taskforge.calibrate`):
   ```bash
   python -m training.eval_before_after \
     --tasks tasks_heldout \
     --before-model Qwen/Qwen2.5-0.5B-Instruct \
     --after-model outputs/grpo-lora \
     --attempts 10 \
     --json outputs/eval_comparison.json
   ```

An interactive notebook combining these steps is at [`colab_pipeline.ipynb`](colab_pipeline.ipynb). For step-by-step Google Colab T4 GPU instructions, see [`RUN_ON_COLAB.md`](RUN_ON_COLAB.md).

**Safety warning:** GRPO training and model evaluation execute model-generated code via `run_task`, which is not a real sandbox. Run them only in an isolated Colab/Kaggle runtime or container with no private files or secrets.
