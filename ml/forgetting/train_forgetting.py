r"""Train & evaluate forgetting prediction models on held-out students (Phase 5, Step 18).

Compares 3 approaches on the exact same user-level held-out split (zero leakage):
1. Rule-based baseline (exponential decay around current SM-2 `interval_days`)
2. Logistic Regression (L2-regularized gradient descent)
3. Half-Life Regression (Duolingo-style HLR: p = 2^(-lag / h), h = 2^(w . x))

Pure Python (zero heavy ML dependencies required!).
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def _sigmoid(z: float) -> float:
    z = max(-30.0, min(30.0, z))
    return 1.0 / (1.0 + math.exp(-z))


def compute_prob_metrics(y_true: list[int], y_prob: list[float]) -> dict[str, float]:
    n = len(y_true)
    eps = 1e-7
    probs = [min(1.0 - eps, max(eps, p)) for p in y_prob]

    log_loss = -sum(t * math.log(p) + (1 - t) * math.log(1.0 - p) for t, p in zip(y_true, probs)) / n
    brier = sum((t - p) ** 2 for t, p in zip(y_true, probs)) / n
    accuracy = sum(1 for t, p in zip(y_true, probs) if (1 if p >= 0.5 else 0) == t) / n

    # Exact rank-based AUC-ROC (Mann-Whitney U)
    positives = [p for t, p in zip(y_true, probs) if t == 1]
    negatives = [p for t, p in zip(y_true, probs) if t == 0]
    if positives and negatives:
        wins = 0.0
        for p in positives:
            for q in negatives:
                if p > q:
                    wins += 1.0
                elif p == q:
                    wins += 0.5
        auc = wins / (len(positives) * len(negatives))
    else:
        auc = 0.5

    return {
        "log_loss": round(log_loss, 4),
        "brier_score": round(brier, 4),
        "auc_roc": round(auc, 4),
        "accuracy": round(accuracy, 4),
    }


def _extract_features(row: dict) -> list[float]:
    lag = float(row["lag_days"])
    reps = float(row["repetitions"])
    prev_int = float(row["prev_interval_days"])
    ease = float(row["ease_factor"])
    correct = float(row["times_correct"])
    wrong = float(row["times_wrong"])
    acc = correct / max(1.0, correct + wrong)
    return [
        math.log1p(lag),
        reps,
        math.log1p(prev_int),
        ease - 2.0,
        acc,
        math.log1p(wrong),
    ]


def _extract_hlr_features(row: dict) -> list[float]:
    reps = float(row["repetitions"])
    ease = float(row["ease_factor"])
    correct = float(row["times_correct"])
    wrong = float(row["times_wrong"])
    acc = correct / max(1.0, correct + wrong)
    return [
        1.0,  # intercept
        reps,
        acc,
        math.log1p(wrong),
        ease - 2.0,
    ]


def _standardize(train_x: list[list[float]], test_x: list[list[float]]):
    dims = len(train_x[0])
    means = [sum(row[d] for row in train_x) / len(train_x) for d in range(dims)]
    stds = [
        math.sqrt(sum((row[d] - means[d]) ** 2 for row in train_x) / len(train_x)) or 1.0
        for d in range(dims)
    ]
    tr = [[(row[d] - means[d]) / stds[d] for d in range(dims)] for row in train_x]
    te = [[(row[d] - means[d]) / stds[d] for d in range(dims)] for row in test_x]
    return tr, te, means, stds


def load_review_split(csv_path: Path) -> tuple[list[dict], list[dict]]:
    rows = []
    with csv_path.open("r", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            rows.append(row)
    users = sorted({r["user_id"] for r in rows})
    split_at = int(len(users) * 0.75)
    train_users = set(users[:split_at])
    train_rows = [r for r in rows if r["user_id"] in train_users]
    test_rows = [r for r in rows if r["user_id"] not in train_users]
    return train_rows, test_rows


def predict_rule_based(rows: list[dict]) -> list[float]:
    """Current rule-based baseline: assumes recall=0.5 at scheduled interval."""
    preds = []
    for row in rows:
        lag = float(row["lag_days"])
        interval = max(0.25, float(row["prev_interval_days"]))
        prob = 2.0 ** (-lag / interval)
        preds.append(min(0.99, max(0.01, prob)))
    return preds


def train_logistic_regression(
    train_rows: list[dict],
    test_rows: list[dict],
    epochs: int = 350,
    lr: float = 0.25,
    l2: float = 0.01,
) -> tuple[list[float], dict]:
    raw_tr = [_extract_features(r) for r in train_rows]
    raw_te = [_extract_features(r) for r in test_rows]
    x_tr, x_te, means, stds = _standardize(raw_tr, raw_te)
    y_tr = [int(r["recalled"]) for r in train_rows]

    dims = len(x_tr[0])
    weights = [0.0] * dims
    bias = 0.0

    for _ in range(epochs):
        grad_w = [0.0] * dims
        grad_b = 0.0
        for x, y in zip(x_tr, y_tr):
            p = _sigmoid(bias + sum(w * v for w, v in zip(weights, x)))
            err = p - y
            grad_b += err
            for d in range(dims):
                grad_w[d] += err * x[d]
        n = len(x_tr)
        bias -= lr * (grad_b / n)
        for d in range(dims):
            weights[d] -= lr * ((grad_w[d] / n) + l2 * weights[d])

    preds = [_sigmoid(bias + sum(w * v for w, v in zip(weights, x))) for x in x_te]
    model = {
        "type": "logistic_regression",
        "feature_names": ["log1p_lag", "repetitions", "log1p_prev_interval", "ease_centered", "accuracy", "log1p_wrong"],
        "weights": [round(w, 6) for w in weights],
        "bias": round(bias, 6),
        "means": [round(m, 6) for m in means],
        "stds": [round(s, 6) for s in stds],
    }
    return preds, model


def train_half_life_regression(
    train_rows: list[dict],
    test_rows: list[dict],
    epochs: int = 350,
    lr: float = 0.15,
    l2: float = 0.01,
) -> tuple[list[float], dict]:
    """Duolingo Half-Life Regression trained with BCE + L2 regularization."""
    x_tr = [_extract_hlr_features(r) for r in train_rows]
    lags_tr = [max(0.1, float(r["lag_days"])) for r in train_rows]
    y_tr = [int(r["recalled"]) for r in train_rows]

    x_te = [_extract_hlr_features(r) for r in test_rows]
    lags_te = [max(0.1, float(r["lag_days"])) for r in test_rows]

    dims = len(x_tr[0])
    weights = [0.0] * dims
    ln2 = math.log(2.0)

    def predict_one(x: list[float], lag: float) -> tuple[float, float]:
        theta = max(-6.0, min(6.0, sum(w * v for w, v in zip(weights, x))))
        half_life = 2.0 ** theta
        p = 2.0 ** (-lag / half_life)
        p = min(1.0 - 1e-6, max(1e-6, p))
        return p, half_life

    for _ in range(epochs):
        grad = [0.0] * dims
        for x, lag, y in zip(x_tr, lags_tr, y_tr):
            p, h = predict_one(x, lag)
            # d(BCE)/d(theta) = (p - y) * (ln2^2 * lag / h)
            # Note: dp/dtheta = p * ln2 * (lag / h) * ln2 = p * (ln2^2) * lag / h
            # Since BCE uses logit z = ln(p/(1-p)), d(BCE)/dp = (p - y)/(p*(1-p))
            # Using stabilized chain factor bounded for smooth convergence:
            dp_dtheta = p * (ln2 * ln2) * (lag / h)
            denom = max(1e-4, p * (1.0 - p))
            d_loss_d_theta = max(-5.0, min(5.0, ((p - y) / denom) * dp_dtheta))
            for d in range(dims):
                grad[d] += d_loss_d_theta * x[d]
        n = len(x_tr)
        for d in range(dims):
            reg = l2 * weights[d] if d > 0 else 0.0
            weights[d] -= lr * ((grad[d] / n) + reg)

    preds = [predict_one(x, lag)[0] for x, lag in zip(x_te, lags_te)]
    model = {
        "type": "half_life_regression",
        "feature_names": ["intercept", "repetitions", "accuracy", "log1p_wrong", "ease_centered"],
        "weights": [round(w, 6) for w in weights],
    }
    return preds, model


def run_training(
    csv_path: Path | None = None,
    results_path: Path | None = None,
    artifact_path: Path | None = None,
) -> dict:
    data_file = csv_path or (ROOT / "ml" / "data" / "review_history.csv")
    out_file = results_path or (ROOT / "ml" / "results" / "forgetting_comparison.json")
    model_file = artifact_path or (ROOT / "ml" / "artifacts" / "forgetting_model.json")

    if not data_file.exists():
        import sys

        sys.path.insert(0, str(ROOT / "ml"))
        from generate_sample_data import generate_review_dataset

        generate_review_dataset(data_file)

    train_rows, test_rows = load_review_split(data_file)
    y_test = [int(r["recalled"]) for r in test_rows]

    rule_preds = predict_rule_based(test_rows)
    rule_metrics = compute_prob_metrics(y_test, rule_preds)

    lr_preds, lr_model = train_logistic_regression(train_rows, test_rows)
    lr_metrics = compute_prob_metrics(y_test, lr_preds)

    hlr_preds, hlr_model = train_half_life_regression(train_rows, test_rows)
    hlr_metrics = compute_prob_metrics(y_test, hlr_preds)

    best_name, best_metrics, best_model = min(
        [
            ("Logistic Regression", lr_metrics, lr_model),
            ("Half-Life Regression (HLR)", hlr_metrics, hlr_model),
        ],
        key=lambda item: item[1]["log_loss"],
    )

    result = {
        "task": "Recall probability / forgetting prediction",
        "dataset": str(data_file.relative_to(ROOT)) if data_file.is_relative_to(ROOT) else str(data_file),
        "train_reviews": len(train_rows),
        "held_out_reviews": len(test_rows),
        "split_strategy": "user-level (75% train students / 25% held-out students)",
        "best_model": best_name,
        "beats_rules_on_log_loss": best_metrics["log_loss"] < rule_metrics["log_loss"],
        "beats_rules_on_brier": best_metrics["brier_score"] < rule_metrics["brier_score"],
        "models": {
            "Rule-Based Baseline (SM-2)": rule_metrics,
            "Logistic Regression": lr_metrics,
            "Half-Life Regression (HLR)": hlr_metrics,
        },
    }

    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(result, indent=2), encoding="utf-8")

    model_file.parent.mkdir(parents=True, exist_ok=True)
    model_file.write_text(json.dumps({"selected": best_name, "model": best_model, "metrics": best_metrics}, indent=2), encoding="utf-8")

    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    run_training()
