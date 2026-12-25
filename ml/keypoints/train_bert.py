r"""Fine-tune BERT / DistilBERT for key-point sentence classification (Phase 5, Step 17).

Compares held-out F1 directly against TextRank on the exact same document split
(`cs_doc1`..`cs_doc6` train, `cs_doc7`..`cs_doc8` held-out test).

Uses a clean PyTorch training loop so it runs reliably on Windows CPU, Linux,
and free Google Colab GPUs without extra `accelerate` requirements.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "ml" / "keypoints"))

from evaluate_textrank import compute_binary_metrics, load_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune BERT/DistilBERT for key-point detection")
    parser.add_argument("--data", type=Path, default=ROOT / "ml" / "data" / "control_systems_sentences.csv")
    parser.add_argument("--model", type=str, default="distilbert-base-uncased")
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--lr", type=float, default=3e-5)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "ml" / "artifacts" / "bert_keypoints")
    parser.add_argument("--results-file", type=Path, default=ROOT / "ml" / "results" / "keypoint_comparison.json")
    args = parser.parse_args()

    try:
        import torch
        from torch.utils.data import DataLoader, Dataset
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
    except ImportError as exc:
        print(
            "Missing ML libraries (transformers/torch). Install them or run on Google Colab GPU:\n"
            "    pip install -r ml/requirements-ml.txt"
        )
        raise SystemExit(1) from exc

    torch.manual_seed(42)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Training {args.model} on device={device} for {args.epochs} epochs...")

    train_rows, test_rows = load_dataset(args.data)
    tokenizer = AutoTokenizer.from_pretrained(args.model)

    class SentenceDataset(Dataset):
        def __init__(self, rows: list[dict]) -> None:
            self.encodings = tokenizer(
                [r["sentence"] for r in rows],
                truncation=True,
                padding=True,
                max_length=128,
            )
            self.labels = [r["label"] for r in rows]

        def __len__(self) -> int:
            return len(self.labels)

        def __getitem__(self, idx: int) -> dict:
            item = {k: torch.tensor(v[idx]) for k, v in self.encodings.items()}
            item["labels"] = torch.tensor(self.labels[idx], dtype=torch.long)
            return item

    train_loader = DataLoader(SentenceDataset(train_rows), batch_size=args.batch_size, shuffle=True)
    test_loader = DataLoader(SentenceDataset(test_rows), batch_size=args.batch_size, shuffle=False)

    model = AutoModelForSequenceClassification.from_pretrained(args.model, num_labels=2).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)

    for epoch in range(1, args.epochs + 1):
        model.train()
        total_loss = 0.0
        for batch in train_loader:
            optimizer.zero_grad()
            batch = {k: v.to(device) for k, v in batch.items()}
            outputs = model(**batch)
            loss = outputs.loss
            loss.backward()
            optimizer.step()
            total_loss += float(loss.item())
        avg_loss = total_loss / max(1, len(train_loader))
        print(f"  Epoch {epoch}/{args.epochs} — train_loss={avg_loss:.4f}")

    model.eval()
    preds: list[int] = []
    y_true: list[int] = []
    with torch.no_grad():
        for batch in test_loader:
            labels = batch.pop("labels").tolist()
            batch = {k: v.to(device) for k, v in batch.items()}
            logits = model(**batch).logits
            batch_preds = torch.argmax(logits, dim=-1).cpu().tolist()
            preds.extend(batch_preds)
            y_true.extend(labels)

    metrics = compute_binary_metrics(y_true, preds)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(args.output_dir))
    tokenizer.save_pretrained(str(args.output_dir))

    existing = json.loads(args.results_file.read_text(encoding="utf-8")) if args.results_file.exists() else {"models": {}}
    existing.setdefault("models", {})["BERT / DistilBERT (Fine-Tuned)"] = {
        **metrics,
        "base_model": args.model,
        "epochs": args.epochs,
        "device": str(device),
        "status": "evaluated",
    }
    args.results_file.parent.mkdir(parents=True, exist_ok=True)
    args.results_file.write_text(json.dumps(existing, indent=2), encoding="utf-8")

    print("Held-out BERT metrics:", json.dumps(metrics, indent=2))
    textrank_f1 = existing.get("models", {}).get("TextRank (Production Baseline)", {}).get("f1")
    if textrank_f1 is not None:
        delta = round(metrics["f1"] - textrank_f1, 4)
        verdict = "BEATS TextRank" if delta > 0 else "does not beat TextRank yet (label more sentences)"
        print(f"Comparison vs TextRank F1 ({textrank_f1}): delta={delta:+.4f} -> {verdict}")


if __name__ == "__main__":
    main()
