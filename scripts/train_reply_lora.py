"""Fine-tune DeBERTa-v3-small with LoRA for reply classification (T4).

This is the supervised alternative to zero-shot and few-shot prompting. It
trains only on the 50-example development split and evaluates on the frozen
150-example test split. The adapter is saved under ``models/reply_deberta_lora``
and the predictions are written to ``results/t4_lora_predictions.jsonl`` so the
main evaluation harness can merge them.

CPU is supported (slow but usable on 50 examples); a GPU is recommended.

Usage:
    python scripts/train_reply_lora.py
    python scripts/train_reply_lora.py --epochs 5 --batch-size 8
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABELS = ["interested", "apply_formally", "no_funding", "decline", "auto_reply"]
LABEL_TO_ID = {label: i for i, label in enumerate(LABELS)}


def load_rows() -> tuple[list[dict], list[dict]]:
    path = ROOT / "eval_sets" / "replies.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return [r for r in rows if r["split"] == "dev"], [r for r in rows if r["split"] == "test"]


def macro_f1(gold: list[str], pred: list[str]) -> float:
    scores = []
    for label in LABELS:
        tp = sum(1 for g, p in zip(gold, pred) if g == label and p == label)
        fp = sum(1 for g, p in zip(gold, pred) if g != label and p == label)
        fn = sum(1 for g, p in zip(gold, pred) if g == label and p != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        scores.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    return sum(scores) / len(scores)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="microsoft/deberta-v3-small")
    parser.add_argument("--epochs", type=float, default=5.0)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--max-length", type=int, default=192)
    parser.add_argument("--fp16", action="store_true", help="Enable fp16 mixed precision (may be unstable on T4)")
    parser.add_argument("--output", type=Path, default=ROOT / "models" / "reply_deberta_lora")
    parser.add_argument("--predictions", type=Path, default=ROOT / "results" / "t4_lora_predictions.jsonl")
    parser.add_argument("--summary", type=Path, default=ROOT / "results" / "t4_lora_summary.json")
    args = parser.parse_args()

    import numpy as np
    import torch
    from datasets import Dataset
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        DataCollatorWithPadding,
        Trainer,
        TrainingArguments,
    )

    train_rows, test_rows = load_rows()
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForSequenceClassification.from_pretrained(
        args.model,
        num_labels=len(LABELS),
        id2label={i: label for i, label in enumerate(LABELS)},
        label2id=LABEL_TO_ID,
    )
    config = LoraConfig(
        task_type=TaskType.SEQ_CLS,
        r=8,
        lora_alpha=16,
        lora_dropout=0.1,
        target_modules=["query_proj", "value_proj"],
        bias="none",
    )
    model = get_peft_model(model, config)
    model.print_trainable_parameters()

    def encode(batch):
        out = tokenizer(
            batch["text"],
            truncation=True,
            max_length=args.max_length,
            padding=False,
        )
        out["labels"] = [LABEL_TO_ID[x] for x in batch["label"]]
        return out

    train_ds = Dataset.from_list([{"text": r["text"], "label": r["label"]} for r in train_rows]).map(
        encode, batched=True, remove_columns=["text", "label"]
    )
    test_ds = Dataset.from_list([{"text": r["text"], "label": r["label"]} for r in test_rows]).map(
        encode, batched=True, remove_columns=["text", "label"]
    )

    def metrics(eval_pred):
        logits, labels = eval_pred
        pred_ids = np.argmax(logits, axis=-1)
        gold = [LABELS[i] for i in labels]
        pred = [LABELS[i] for i in pred_ids]
        return {
            "accuracy": float(np.mean(np.array(pred_ids) == np.array(labels))),
            "macro_f1": macro_f1(gold, pred),
        }

    training_args = TrainingArguments(
        output_dir=str(args.output / "checkpoints"),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        learning_rate=args.lr,
        eval_strategy="epoch",
        save_strategy="no",
        logging_steps=10,
        report_to="none",
        use_cpu=not torch.cuda.is_available(),
        fp16=args.fp16 and torch.cuda.is_available(),
        seed=4009,
    )
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=test_ds,
        data_collator=DataCollatorWithPadding(tokenizer),
        compute_metrics=metrics,
    )
    started = time.perf_counter()
    trainer.train()
    train_seconds = time.perf_counter() - started
    eval_result = trainer.evaluate()
    args.output.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(args.output)
    tokenizer.save_pretrained(args.output)

    started = time.perf_counter()
    logits = trainer.predict(test_ds).predictions
    pred_ids = np.argmax(logits, axis=-1)
    elapsed_ms = (time.perf_counter() - started) * 1000
    gold = [r["label"] for r in test_rows]
    pred = [LABELS[i] for i in pred_ids]
    args.predictions.parent.mkdir(parents=True, exist_ok=True)
    with args.predictions.open("w", encoding="utf-8") as stream:
        for row, label in zip(test_rows, pred):
            stream.write(json.dumps({"id": row["id"], "gold": row["label"], "prediction": label}) + "\n")
    summary = {
        "task": "T4 LoRA DeBERTa-v3-small",
        "model": args.model,
        "adapter": str(args.output),
        "train_examples": len(train_rows),
        "test_examples": len(test_rows),
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "lr": args.lr,
        "train_seconds": round(train_seconds, 1),
        "eval": {
            k: round(float(v), 4)
            for k, v in eval_result.items()
            if isinstance(v, (int, float))
        },
        "macro_f1": round(macro_f1(gold, pred), 4),
        "accuracy": round(sum(g == p for g, p in zip(gold, pred)) / len(gold), 4),
        "inference_ms_per_example": round(elapsed_ms / max(1, len(test_rows)), 1),
        "cost_usd": 0.0,
        "device": "cuda" if torch.cuda.is_available() else "cpu",
    }
    args.summary.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
