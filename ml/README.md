# Phase 5: ML & DL Experiments (Steps 17 & 18)

Everything here keeps the main FastAPI web app fast and lightweight while giving you **real, reproducible training and held-out comparison results** for your report.

## 1. Key-Point Detection: TextRank vs TF-IDF vs BERT (Step 17)
- Dataset: `ml/data/control_systems_sentences.csv` (64 labelled Control Systems sentences across 8 documents; strict document-level split `cs_doc1`–`cs_doc6` train, `cs_doc7`–`cs_doc8` held-out test).
- Run TextRank + TF-IDF baseline (fast, pure Python):
  ```powershell
  backend\.venv\Scripts\python.exe ml\keypoints\evaluate_textrank.py
  ```
- Fine-tune **BERT / DistilBERT** (local or free Google Colab GPU):
  ```powershell
  pip install -r ml\requirements-ml.txt
  python ml\keypoints\train_bert.py --model distilbert-base-uncased --epochs 5
  ```
  *Tip:* Keep labelling real sentences from your own notes to grow `control_systems_sentences.csv` to 300+ rows for stronger BERT gains.

## 2. Forgetting Prediction: Rule-Based vs Logistic vs Half-Life Regression (Step 18)
- Dataset: `ml/data/review_history.csv` (generated deterministically by `ml/generate_sample_data.py` — swap with real student logs from Supabase once your beta completes).
- Train & evaluate all 3 models (pure Python, strict user-level held-out split):
  ```powershell
  backend\.venv\Scripts\python.exe ml\forgetting\train_forgetting.py
  ```
- Best model weights are saved to `ml/artifacts/forgetting_model.json`.

## 3. Generate the Report Table
```powershell
backend\.venv\Scripts\python.exe ml\generate_report.py
```
Outputs `ml/results/RESULTS_TABLE.md` ready to copy into your mini-project / thesis report.
