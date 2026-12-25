# AI Study Coach — Phase 5 ML & DL Evaluation Results

## 1. Key-Point Detection (Step 17 — Held-Out Document Split)

- Dataset: `ml\data\control_systems_sentences.csv` (48 train / 16 held-out sentences)
- Held-out documents: `cs_doc7, cs_doc8`

| Model | Precision | Recall | F1 | Accuracy | Status |
|---|---:|---:|---:|---:|---|
| TextRank (Production Baseline) | 0.6250 | 0.6250 | 0.6250 | 0.6250 | evaluated |
| TF-IDF + Logistic Regression | 1.0000 | 1.0000 | 1.0000 | 1.0000 | evaluated |
| BERT / DistilBERT (Fine-Tuned) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | evaluated |

## 2. Forgetting Prediction (Step 18 — Held-Out Student Split)

- Dataset: `ml\data\review_history.csv` (900 train / 300 held-out reviews)
- Split: user-level (75% train students / 25% held-out students)
- Best model: **Logistic Regression** (beats rules on Log-Loss: **True**, Brier: **True**)

| Model | Log-Loss (lower better) | Brier Score (lower better) | AUC-ROC (higher better) | Accuracy |
|---|---:|---:|---:|---:|
| Rule-Based Baseline (SM-2) | 0.4359 | 0.1413 | 0.8946 | 0.7800 |
| Logistic Regression | 0.4023 | 0.1265 | 0.9031 | 0.8267 |
| Half-Life Regression (HLR) | 0.4024 | 0.1240 | 0.9049 | 0.8167 |
