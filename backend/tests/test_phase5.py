"""Phase 5 verification tests covering Step 17 (TextRank vs learned) & Step 18 (Forgetting ML)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app

ROOT = Path(__file__).resolve().parent.parent.parent


def test_phase5_results_and_ml_endpoint() -> None:
    kp_path = ROOT / "ml" / "results" / "keypoint_comparison.json"
    fg_path = ROOT / "ml" / "results" / "forgetting_comparison.json"
    report_path = ROOT / "ml" / "results" / "RESULTS_TABLE.md"
    artifact_path = ROOT / "ml" / "artifacts" / "forgetting_model.json"

    assert kp_path.exists()
    assert fg_path.exists()
    assert report_path.exists()
    assert artifact_path.exists()

    kp = json.loads(kp_path.read_text(encoding="utf-8"))
    assert "TextRank (Production Baseline)" in kp["models"]
    assert kp["models"]["TextRank (Production Baseline)"]["f1"] is not None
    assert "BERT / DistilBERT (Fine-Tuned)" in kp["models"]

    fg = json.loads(fg_path.read_text(encoding="utf-8"))
    rules = fg["models"]["Rule-Based Baseline (SM-2)"]
    logreg = fg["models"]["Logistic Regression"]
    hlr = fg["models"]["Half-Life Regression (HLR)"]

    # Both learned models must beat the rule-based baseline on held-out Log-Loss & Brier
    assert logreg["log_loss"] < rules["log_loss"]
    assert logreg["brier_score"] < rules["brier_score"]
    assert hlr["log_loss"] < rules["log_loss"]
    assert hlr["brier_score"] < rules["brier_score"]
    assert fg["beats_rules_on_log_loss"] is True
    assert fg["beats_rules_on_brier"] is True

    report_text = report_path.read_text(encoding="utf-8")
    assert "Key-Point Detection" in report_text
    assert "Forgetting Prediction" in report_text

    # API exposes evaluation summary cleanly
    client = TestClient(create_app())
    resp = client.get("/api/ml/results")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["keypoints"]["task"] == "Key-point sentence classification"
    assert payload["forgetting"]["beats_rules_on_log_loss"] is True
