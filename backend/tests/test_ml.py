"""Tests IA du programmeur B : prétraitement, modèle, repli et format de sortie."""

from __future__ import annotations

from pathlib import Path

import pytest

from antiarnaque import create_app
from antiarnaque.analyzer import (
    HEURISTIC_ENGINE_NAME,
    ML_ENGINE_NAME,
    active_engine_name,
    analyze_message,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
MODEL_PATH = BACKEND_DIR / "models" / "spam_model.joblib"
MISSING_PATH = BACKEND_DIR / "models" / "absent_pour_test.joblib"

CONTRACT_KEYS = {
    "score",
    "label",
    "risk_level",
    "reasons",
    "signals",
    "engine",
}


def _assert_contract(result: dict) -> None:
    assert set(result) == CONTRACT_KEYS
    assert isinstance(result["score"], (int, float))
    assert not isinstance(result["score"], bool)
    assert 0.0 <= result["score"] <= 1.0
    assert result["label"] in {"spam", "legit"}
    assert result["risk_level"] in {"FAIBLE", "MOYEN", "ELEVE"}
    assert 1 <= len(result["reasons"]) <= 10
    assert all(isinstance(r, str) and r.strip() and len(r) <= 300 for r in result["reasons"])
    assert isinstance(result["signals"], list) and len(result["signals"]) <= 10
    assert all(isinstance(s, str) and s.strip() for s in result["signals"])
    assert isinstance(result["engine"], str) and len(result["engine"]) <= 64


def test_active_engine_name_respects_configuration():
    assert active_engine_name("heuristic", model_path=str(MODEL_PATH)) == HEURISTIC_ENGINE_NAME
    assert active_engine_name("auto", model_path=str(MODEL_PATH)) == ML_ENGINE_NAME
    assert active_engine_name("ml", model_path=str(MODEL_PATH)) == ML_ENGINE_NAME
    assert active_engine_name("auto", model_path=str(MISSING_PATH)) == HEURISTIC_ENGINE_NAME
    assert active_engine_name("ml", model_path=str(MISSING_PATH)) == HEURISTIC_ENGINE_NAME


def test_model_loading_fallback_when_absent_or_corrupt(tmp_path: Path):
    corrupt = tmp_path / "corrupt.joblib"
    corrupt.write_bytes(b"ceci n'est pas un artefact joblib")

    for path in (MISSING_PATH, corrupt):
        for mode in ("auto", "ml"):
            result = analyze_message(
                "Félicitations, vous avez gagné un prix, envoyez votre code OTP.",
                engine=mode,
                model_path=str(path),
            )
            _assert_contract(result)
            assert result["engine"] == HEURISTIC_ENGINE_NAME
            assert active_engine_name(mode, model_path=str(path)) == HEURISTIC_ENGINE_NAME


@pytest.mark.skipif(not MODEL_PATH.is_file(), reason="modèle entraîné absent")
def test_ml_analyze_spam_contract_and_explanations():
    secret = "JETON_SECRET_UNIQUE_ABC123XYZ"
    message = (
        "Félicitations, vous avez gagné 500 000 FCFA. "
        "Envoyez votre code OTP sur http://exemple.invalid/gain "
        f"avant expiration, {secret}."
    )
    result = analyze_message(message, engine="ml", model_path=str(MODEL_PATH))

    _assert_contract(result)
    assert result["engine"] == ML_ENGINE_NAME
    assert result["label"] == "spam"
    assert result["risk_level"] in {"MOYEN", "ELEVE"}
    assert result["score"] > 0.4
    assert result["signals"]
    assert secret not in str(result)
    assert "__" not in str(result["signals"])  # entités traduites en libellés lisibles


@pytest.mark.skipif(not MODEL_PATH.is_file(), reason="modèle entraîné absent")
@pytest.mark.parametrize(
    "message",
    [
        "Bonjour, je rentre ce soir.",
        "Salut, on se retrouve devant la gare à 18h ?",
        "Merci beaucoup pour ton aide hier, à bientôt !",
        "A" * 500,
        "😀🔥☎️ 123",
    ],
)
def test_ml_score_stays_bounded_on_controlled_inputs(message: str):
    result = analyze_message(message, engine="ml", model_path=str(MODEL_PATH))
    _assert_contract(result)
    assert result["engine"] == ML_ENGINE_NAME


@pytest.mark.skipif(not MODEL_PATH.is_file(), reason="modèle entraîné absent")
def test_ml_neutral_message_has_no_signal_and_single_reason():
    result = analyze_message("Bonjour, je rentre ce soir.", engine="ml", model_path=str(MODEL_PATH))
    _assert_contract(result)
    assert result["label"] == "legit"
    assert result["risk_level"] == "FAIBLE"
    assert result["score"] == 0.0
    assert result["signals"] == []
    assert len(result["reasons"]) == 1


@pytest.mark.skipif(not MODEL_PATH.is_file(), reason="modèle entraîné absent")
@pytest.mark.parametrize("mode", ["auto", "ml"])
def test_api_uses_ml_engine_and_keeps_contract(mode: str):
    client = create_app(
        {"TESTING": True, "ANALYSIS_ENGINE": mode, "MODEL_PATH": str(MODEL_PATH)}
    ).test_client()

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.get_json()["engine"] == ML_ENGINE_NAME

    response = client.post(
        "/api/analyze",
        json={
            "message": "Félicitations, vous avez gagné 500 000 FCFA. Envoyez votre code OTP."
        },
    )
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    payload = response.get_json()
    _assert_contract(payload)
    assert payload["engine"] == ML_ENGINE_NAME
    assert payload["label"] == "spam"


def test_api_falls_back_to_heuristic_when_model_missing():
    client = create_app(
        {"TESTING": True, "ANALYSIS_ENGINE": "ml", "MODEL_PATH": str(MISSING_PATH)}
    ).test_client()

    assert client.get("/api/health").get_json()["engine"] == HEURISTIC_ENGINE_NAME
    response = client.post(
        "/api/analyze",
        json={"message": "Félicitations, vous avez gagné un prix. Envoyez votre code OTP."},
    )
    assert response.status_code == 200
    assert response.get_json()["engine"] == HEURISTIC_ENGINE_NAME
