"""LoRA supervised fine-tuning (SFT) script for TaskForge exported JSONL data.

Designed to run on a free Colab or Kaggle T4 GPU (16 GB VRAM) using a small
open model such as Qwen/Qwen2.5-0.5B-Instruct.

Note: Never run model training or execute model-generated code on a machine
with private files or secrets.
"""

import argparse
from pathlib import Path

from training.data import format_sft_example, load_jsonl_examples

DEFAULT_MODEL = "Qwen/Qwen2.5-0.5B-Instruct"


def train_sft(
    data_path: str | Path,
    output_dir: str | Path,
    *,
    model_name: str = DEFAULT_MODEL,
    epochs: int = 3,
    learning_rate: float = 2e-4,
    batch_size: int = 1,
    grad_accum: int = 4,
    lora_r: int = 8,
    lora_alpha: int = 16,
    max_seq_length: int = 1024,
) -> Path:
    """Fine-tune a small open model with LoRA on exported TaskForge JSONL data."""
    import torch
    from datasets import Dataset
    from peft import LoraConfig
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from trl import SFTConfig, SFTTrainer

    raw_records = load_jsonl_examples(data_path)
    if not raw_records:
        raise ValueError(f"no training examples found in {data_path}")

    formatted = [format_sft_example(rec) for rec in raw_records]
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    texts = [
        tokenizer.apply_chat_template(
            row["messages"],
            tokenize=False,
            add_generation_prompt=False,
        )
        for row in formatted
    ]
    dataset = Dataset.from_dict({"text": texts})

    use_fp16 = torch.cuda.is_available()
    model = AutoModelForCausalLM.from_pretrained(
        model_name,
        torch_dtype=torch.float16 if use_fp16 else torch.float32,
        device_map="auto" if torch.cuda.is_available() else None,
    )

    peft_config = LoraConfig(
        r=lora_r,
        lora_alpha=lora_alpha,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    )

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    args = SFTConfig(
        output_dir=str(out_path),
        num_train_epochs=epochs,
        per_device_train_batch_size=batch_size,
        gradient_accumulation_steps=grad_accum,
        learning_rate=learning_rate,
        logging_steps=1,
        save_strategy="epoch",
        fp16=use_fp16,
        max_length=max_seq_length,
        dataset_text_field="text",
        report_to="none",
    )

    trainer = SFTTrainer(
        model=model,
        args=args,
        train_dataset=dataset,
        processing_class=tokenizer,
        peft_config=peft_config,
    )
    trainer.train()
    trainer.save_model(str(out_path))
    tokenizer.save_pretrained(str(out_path))
    return out_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LoRA SFT on exported TaskForge data.")
    parser.add_argument("--data", required=True, help="JSONL file from taskforge export")
    parser.add_argument("--out", default="outputs/sft-lora", help="checkpoint output directory")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Hugging Face model ID")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--grad-accum", type=int, default=4)
    args = parser.parse_args(argv)

    saved = train_sft(
        args.data,
        args.out,
        model_name=args.model,
        epochs=args.epochs,
        learning_rate=args.lr,
        batch_size=args.batch_size,
        grad_accum=args.grad_accum,
    )
    print(f"Saved LoRA adapter to {saved}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
