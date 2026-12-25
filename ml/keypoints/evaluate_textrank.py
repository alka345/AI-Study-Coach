r"""Evaluate TextRank (production) and a lightweight TF-IDF baseline on held-out notes.

Uses a strict document-level split:
- Train: cs_doc1 .. cs_doc6 (48 sentences)
- Held-out Test: cs_doc7 .. cs_doc8 (16 sentences)

Run from repo root:
    backend\.venv\Scripts\python.exe ml\keypoints\evaluate_textrank.py
"""

from __future__ import annotations

import csv
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.services.textrank import STOPWORDS, score_sentences_textrank

TEST_DOCS = {"cs_doc7", "cs_doc8"}
_WORD_RE = re.compile(r"[a-z0-9]+")


def compute_binary_metrics(y_true: list[int], y_pred: list[int]) -> dict[str, float]:
    tp = sum(1 for t, p in zip(y_true, y_pred) if t == 1 and p == 1)
    fp = sum(1 for t, p in zip(y_true, y_pred) if t == 0 and p == 1)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t == 1 and p == 0)
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    accuracy = sum(1 for t, p in zip(y_true, y_pred) if t == p) / len(y_true) if y_true else 0.0
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "accuracy": round(accuracy, 4),
        "tp": tp,
        "fp": fp,
        "fn": fn,
    }


def load_dataset(csv_path: Path) -> tuple[list[dict], list[dict]]:
    rows = []
    with csv_path.open("r", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            rows.append(
                {
                    "doc_id": row["doc_id"],
                    "page_number": int(row["page_number"]),
                    "sentence": row["sentence"].strip(),
                    "label": int(row["label"]),
                }
            )
    train_rows = [r for r in rows if r["doc_id"] not in TEST_DOCS]
    test_rows = [r for r in rows if r["doc_id"] in TEST_DOCS]
    return train_rows, test_rows


def eval_textrank_on_heldout(test_rows: list[dict], top_ratio: float = 0.5) -> dict[str, float]:
    by_doc: dict[str, list[dict]] = {}
    for row in test_rows:
        by_doc.setdefault(row["doc_id"], []).append(row)

    y_true: list[int] = []
    y_pred: list[int] = []
    for doc_id in sorted(by_doc.keys()):
        doc_rows = by_doc[doc_id]
        sentences = [r["sentence"] for r in doc_rows]
        scores = score_sentences_textrank(sentences)
        k = max(1, round(len(sentences) * top_ratio))
        ranked = sorted(range(len(sentences)), key=lambda i: (-scores[i], i))
        selected = set(ranked[:k])
        for idx, row in enumerate(doc_rows):
            y_true.append(row["label"])
            y_pred.append(1 if idx in selected else 0)
    return compute_binary_metrics(y_true, y_pred)


def _tokenize(text: str) -> list[str]:
    return [t for t in _WORD_RE.findall(text.lower()) if len(t) > 1 and t not in STOPWORDS]


def train_and_eval_tfidf_logreg(
    train_rows: list[dict],
    test_rows: list[dict],
    epochs: int = 400,
    lr: float = 0.6,
    l2: float = 0.01,
) -> dict[str, float]:
    """Pure-Python TF-IDF + L2 Logistic Regression baseline (fast CPU benchmark)."""
    doc_freq: Counter[str] = Counter()
    train_tokens = [_tokenize(r["sentence"]) for r in train_rows]
    for toks in train_tokens:
        for tok in set(toks):
            doc_freq[tok] += 1

    n_docs = len(train_rows)
    vocab = sorted(doc_freq.keys())
    vocab_idx = {tok: i for i, tok in enumerate(vocab)}
    idf = {tok: math.log((n_docs + 1) / (df + 1)) + 1.0 for tok, df in doc_freq.items()}

    def vectorize(tokens: list[str]) -> dict[int, float]:
        counts = Counter(tokens)
        vec: dict[int, float] = {}
        for tok, c in counts.items():
            if tok in vocab_idx:
                vec[vocab_idx[tok]] = (c / max(1, len(tokens))) * idf[tok]
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {k: v / norm for k, v in vec.items()}

    x_train = [vectorize(toks) for toks in train_tokens]
    y_train = [r["label"] for r in train_rows]
    x_test = [vectorize(_tokenize(r["sentence"])) for r in test_rows]
    y_test = [r["label"] for r in test_rows]

    weights = [0.0] * len(vocab)
    bias = 0.0

    for _ in range(epochs):
        grad_w = [0.0] * len(vocab)
        grad_b = 0.0
        for x, y in zip(x_train, y_train):
            z = bias + sum(weights[idx] * val for idx, val in x.items())
            z = max(-30.0, min(30.0, z))
            pred = 1.0 / (1.0 + math.exp(-z))
            err = pred - y
            grad_b += err
            for idx, val in x.items():
                grad_w[idx] += err * val
        scale = 1.0 / len(x_train)
        bias -= lr * grad_b * scale
        for i in range(len(weights)):
            weights[i] -= lr * (grad_w[i] * scale + l2 * weights[i])

    y_pred = []
    for x in x_test:
        z = bias + sum(weights[idx] * val for idx, val in x.items())
        prob = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))
        y_pred.append(1 if prob >= 0.5 else 0)

    return compute_binary_metrics(y_test, y_pred)


def run_evaluation(
    csv_path: Path | None = None,
    results_path: Path | None = None,
) -> dict:
    data_file = csv_path or (ROOT / "ml" / "data" / "control_systems_sentences.csv")
    out_file = results_path or (ROOT / "ml" / "results" / "keypoint_comparison.json")

    train_rows, test_rows = load_dataset(data_file)
    textrank_metrics = eval_textrank_on_heldout(test_rows)
    tfidf_metrics = train_and_eval_tfidf_logreg(train_rows, test_rows)

    existing: dict = {}
    if out_file.exists():
        try:
            existing = json.loads(out_file.read_text(encoding="utf-8"))
        except Exception:
            existing = {}

    models = existing.get("models", {})
    models["TextRank (Production Baseline)"] = {
        **textrank_metrics,
        "status": "evaluated",
    }
    models["TF-IDF + Logistic Regression"] = {
        **tfidf_metrics,
        "status": "evaluated",
    }
    if "BERT / DistilBERT (Fine-Tuned)" not in models:
        models["BERT / DistilBERT (Fine-Tuned)"] = {
            "precision": None,
            "recall": None,
            "f1": None,
            "accuracy": None,
            "status": "pending_gpu_run (run ml/keypoints/train_bert.py)",
        }

    result = {
        "task": "Key-point sentence classification",
        "dataset": str(data_file.relative_to(ROOT)) if data_file.is_relative_to(ROOT) else str(data_file),
        "train_sentences": len(train_rows),
        "held_out_sentences": len(test_rows),
        "held_out_docs": sorted(TEST_DOCS),
        "models": models,
    }

    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    run_evaluation()
