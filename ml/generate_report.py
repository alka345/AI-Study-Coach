"""Build a report-ready Markdown comparison table for Phase 5 (Steps 17 & 18)."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def build_results_markdown(
    kp_path: Path | None = None,
    fg_path: Path | None = None,
    out_path: Path | None = None,
) -> Path:
    kp_file = kp_path or (ROOT / "ml" / "results" / "keypoint_comparison.json")
    fg_file = fg_path or (ROOT / "ml" / "results" / "forgetting_comparison.json")
    report_file = out_path or (ROOT / "ml" / "results" / "RESULTS_TABLE.md")

    lines = ["# AI Study Coach — Phase 5 ML & DL Evaluation Results", ""]

    if kp_file.exists():
        kp = json.loads(kp_file.read_text(encoding="utf-8"))
        lines += [
            "## 1. Key-Point Detection (Step 17 — Held-Out Document Split)",
            "",
            f"- Dataset: `{kp['dataset']}` ({kp['train_sentences']} train / {kp['held_out_sentences']} held-out sentences)",
            f"- Held-out documents: `{', '.join(kp['held_out_docs'])}`",
            "",
            "| Model | Precision | Recall | F1 | Accuracy | Status |",
            "|---|---:|---:|---:|---:|---|",
        ]
        for name, m in kp["models"].items():
            p = f"{m['precision']:.4f}" if m.get("precision") is not None else "—"
            r = f"{m['recall']:.4f}" if m.get("recall") is not None else "—"
            f1 = f"{m['f1']:.4f}" if m.get("f1") is not None else "—"
            acc = f"{m['accuracy']:.4f}" if m.get("accuracy") is not None else "—"
            lines.append(f"| {name} | {p} | {r} | {f1} | {acc} | {m.get('status', 'evaluated')} |")
        lines.append("")

    if fg_file.exists():
        fg = json.loads(fg_file.read_text(encoding="utf-8"))
        lines += [
            "## 2. Forgetting Prediction (Step 18 — Held-Out Student Split)",
            "",
            f"- Dataset: `{fg['dataset']}` ({fg['train_reviews']} train / {fg['held_out_reviews']} held-out reviews)",
            f"- Split: {fg['split_strategy']}",
            f"- Best model: **{fg['best_model']}** (beats rules on Log-Loss: **{fg['beats_rules_on_log_loss']}**, Brier: **{fg['beats_rules_on_brier']}**)",
            "",
            "| Model | Log-Loss (lower better) | Brier Score (lower better) | AUC-ROC (higher better) | Accuracy |",
            "|---|---:|---:|---:|---:|",
        ]
        for name, m in fg["models"].items():
            lines.append(
                f"| {name} | {m['log_loss']:.4f} | {m['brier_score']:.4f} | {m['auc_roc']:.4f} | {m['accuracy']:.4f} |"
            )
        lines.append("")

    report_file.parent.mkdir(parents=True, exist_ok=True)
    report_file.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote report: {report_file}")
    return report_file


if __name__ == "__main__":
    build_results_markdown()
