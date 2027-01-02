"""Tests de l'artefact et des métriques produits par l'entraînement (B2)."""

from __future__ import annotations

import json
from pathlib import Path

import joblib

from antiarnaque.analyzer import ML_ENGINE_NAME, preprocess

BACKEND_DIR = Path(__file__).resolve().parents[1]
MODEL_PATH = BACKEND_DIR / "models" / "spam_model.joblib"
METRICS_PATH = BACKEND_DIR / "models" / "metrics.json"


def test_model_artifact_has_expected_contract():
    bundle = joblib.load(MODEL_PATH)
    assert set(bundle) >= {
        "version",
        "engine",
        "vectorizer",
        "classifier",
        "spam_index",
        "threshold",
        "prior",
    }
    assert bundle["engine"] == ML_ENGINE_NAME
    assert bundle["spam_index"] in (0, 1)
    assert 0.0 <= float(bundle["threshold"]) <= 1.0
    assert 0.0 <= float(bundle["prior"]) <= 1.0
    assert len(bundle["vectorizer"].get_feature_names_out()) > 0


def test_metrics_report_matches_artifact_and_is_sensitive_free():
    bundle = joblib.load(MODEL_PATH)
    metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    assert metrics["model"] == ML_ENGINE_NAME
    assert metrics["selection"]["threshold"] == bundle["threshold"]
    assert metrics["selection"]["alpha"] == bundle["classifier"].alpha
    test_metrics = metrics["test"]["all"]
    assert test_metrics["accuracy"] >= 0.90
    assert 0.0 <= test_metrics["false_positive_rate"] <= 1.0
    assert "message" not in str(metrics["false_negatives_spam_as_ham"]).lower()


def test_training_and_inference_share_preprocessing():
    bundle = joblib.load(MODEL_PATH)
    text = preprocess("Félicitations, gagnez 500 000 FCFA : http://exemple.invalid")
    vector = bundle["vectorizer"].transform([text])
    assert vector.shape[0] == 1
    assert vector.nnz > 0
