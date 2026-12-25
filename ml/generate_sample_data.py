"""Generate a realistic spaced-repetition review dataset for Phase 5 Step 18.

Simulates student recall events following an exponential/half-life forgetting
curve (inspired by Duolingo's Half-Life Regression dataset format) so you can
train and evaluate forgetting models immediately — and later swap in real
beta user logs exported from Supabase (`revision_items` + `quiz_attempts`).
"""

from __future__ import annotations

import csv
import math
import random
from pathlib import Path

TOPICS = [
    "Routh Hurwitz",
    "Bode Plot",
    "Nyquist Criterion",
    "Root Locus",
    "PID Controller",
    "Steady State Error",
    "Gain Margin",
    "Phase Margin",
    "Lead Compensator",
    "Lag Compensator",
    "State Space",
    "Time Response",
]


def generate_review_dataset(output_path: Path, num_rows: int = 1200, seed: int = 42) -> Path:
    rng = random.Random(seed)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    rows = []
    for i in range(num_rows):
        user_id = f"student_{(i % 40) + 1:02d}"
        topic = rng.choice(TOPICS)
        repetitions = rng.choices([0, 1, 2, 3, 4, 5], weights=[28, 22, 18, 14, 10, 8])[0]
        times_correct = repetitions + rng.randint(0, 3)
        times_wrong = rng.choices([0, 1, 2, 3, 4], weights=[30, 26, 20, 14, 10])[0]
        ease_factor = round(min(3.0, max(1.3, 2.2 + 0.12 * times_correct - 0.18 * times_wrong + rng.gauss(0, 0.15))), 2)
        prev_interval_days = round(max(0.25, (1.5 ** repetitions) * (ease_factor / 2.2) + rng.uniform(-0.2, 0.4)), 2)

        # True latent half-life (days) — grows with successful reps & accuracy, shrinks with misses
        acc = times_correct / max(1, times_correct + times_wrong)
        log2_h = -0.3 + 0.72 * repetitions + 1.35 * acc - 0.42 * math.log1p(times_wrong) + 0.25 * (ease_factor - 2.0)
        true_half_life = max(0.35, 2.0 ** log2_h)

        # Observed lag between last review and next test
        lag_days = round(max(0.25, rng.expovariate(1.0 / 5.5)), 2)
        recall_prob = 2.0 ** (-lag_days / true_half_life)
        # Small label noise mirroring real student variability
        recall_prob = min(0.98, max(0.02, recall_prob))
        recalled = 1 if rng.random() < recall_prob else 0

        rows.append(
            {
                "user_id": user_id,
                "topic": topic,
                "lag_days": lag_days,
                "repetitions": repetitions,
                "prev_interval_days": prev_interval_days,
                "ease_factor": ease_factor,
                "times_correct": times_correct,
                "times_wrong": times_wrong,
                "recalled": recalled,
            }
        )

    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "user_id",
                "topic",
                "lag_days",
                "repetitions",
                "prev_interval_days",
                "ease_factor",
                "times_correct",
                "times_wrong",
                "recalled",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {output_path}")
    return output_path


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "data" / "review_history.csv"
    generate_review_dataset(out)
