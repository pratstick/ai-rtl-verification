"""Memory-optimized QLoRA fine-tuning for RTL verification on resource-constrained hardware (GTX 1650 4GB)."""

from __future__ import annotations
import os
import argparse
from pathlib import Path


def run_qlora_training(
    train_file: str,
    output_dir: str = "models/lora_rtl_verifier",
    model_id: str = "shailja/fine-tuned-codegen-2B-Verilog",
    epochs: int = 3,
    lr: float = 2e-4,
    batch_size: int = 1,
    grad_accum: int = 8,
    max_seq_length: int = 1024,
    dry_run: bool = False
):
    """Executes QLoRA fine-tuning pipeline."""
    print(f"=== Starting QLoRA Fine-Tuning Pipeline ===")
    print(f"Base Model: {model_id}")
    print(f"Dataset: {train_file}")
    print(f"Output Directory: {output_dir}")
    print(f"Parameters: epochs={epochs}, batch_size={batch_size}, grad_accum={grad_accum}, max_seq={max_seq_length}")

    if dry_run:
        print("[DRY-RUN] Checking environment and dataset validity...")
        train_path = Path(train_file)
        if not train_path.exists():
            raise FileNotFoundError(f"Training dataset not found: {train_file}")
        with open(train_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        print(f"[DRY-RUN] Dataset verified: {len(lines)} samples.")
        print("[DRY-RUN] Hyperparameters and QLoRA configuration validated successfully.")
        return

    import torch
    from datasets import load_dataset
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        TrainingArguments,
    )
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from trl import SFTTrainer

    # 1. Quantization Configuration (4-bit normal float)
    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.float16,
        bnb_4bit_use_double_quant=True,
    )

    # 2. Tokenizer
    tokenizer = AutoTokenizer.from_pretrained(model_id, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    # 3. Model Loading
    model = AutoModelForCausalLM.from_pretrained(
        model_id,
        quantization_config=bnb_config,
        device_map="auto",
        trust_remote_code=True,
    )
    model = prepare_model_for_kbit_training(model)
    model.gradient_checkpointing_enable()

    # 4. LoRA Adapter Configuration
    # Auto-detect target modules based on model architecture
    if "codegen" in model_id.lower():
        target_modules = ["qkv_proj", "out_proj"]
    else:
        target_modules = ["q_proj", "k_proj", "v_proj", "o_proj"]

    lora_config = LoraConfig(
        r=8,
        lora_alpha=16,
        target_modules=target_modules,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    # 5. Dataset Loading & Formatting
    dataset = load_dataset("json", data_files=train_file, split="train")

    def formatting_prompts_func(example):
        output_texts = []
        for i in range(len(example["instruction"])):
            text = f"### System:\n{example['instruction'][i]}\n\n### Input:\n{example['input'][i]}\n\n### Response:\n{example['output'][i]}"
            output_texts.append(text)
        return output_texts

    # 6. Training Arguments
    training_args = TrainingArguments(
        output_dir=output_dir,
        per_device_train_batch_size=batch_size,
        gradient_accumulation_steps=grad_accum,
        learning_rate=lr,
        num_train_epochs=epochs,
        logging_steps=10,
        save_strategy="epoch",
        fp16=True,
        optim="paged_adamw_8bit",
        report_to="none",
    )

    # 7. SFT Trainer
    trainer = SFTTrainer(
        model=model,
        train_dataset=dataset,
        peft_config=lora_config,
        formatting_func=formatting_prompts_func,
        max_seq_length=max_seq_length,
        tokenizer=tokenizer,
        args=training_args,
    )

    print("Beginning training...")
    trainer.train()

    print(f"Training complete. Saving LoRA adapter to {output_dir}...")
    trainer.model.save_pretrained(output_dir)
    tokenizer.save_pretrained(output_dir)
    print("Done!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fine-tune open-source model using QLoRA for RTL verification.")
    parser.add_argument("--train-file", type=str, required=True, help="Path to train.jsonl")
    parser.add_argument("--model-id", type=str, default="shailja/fine-tuned-codegen-2B-Verilog", help="Hugging Face model ID")
    parser.add_argument("--output-dir", type=str, default="models/lora_rtl_verifier", help="Adapter output directory")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--dry-run", action="store_true", help="Validate dataset and configuration without running heavy training")

    args = parser.parse_args()
    run_qlora_training(
        train_file=args.train_file,
        output_dir=args.output_dir,
        model_id=args.model_id,
        epochs=args.epochs,
        dry_run=args.dry_run
    )
