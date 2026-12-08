from __future__ import annotations

from antiarnaque.analyzer import ENGINE_NAME, analyze_message, risk_level_for_score


def test_risk_level_thresholds_match_android_client():
    assert risk_level_for_score(0.0) == "FAIBLE"
    assert risk_level_for_score(0.3999) == "FAIBLE"
    assert risk_level_for_score(0.40) == "MOYEN"
    assert risk_level_for_score(0.7499) == "MOYEN"
    assert risk_level_for_score(0.75) == "ELEVE"
    assert risk_level_for_score(1.0) == "ELEVE"


def test_analyze_message_shape_is_contract_compliant():
    result = analyze_message("Félicitations, vous avez gagné un prix. Envoyez votre code OTP.")

    assert set(result) == {
        "score",
        "label",
        "risk_level",
        "reasons",
        "signals",
        "engine",
    }
    assert 0.0 <= result["score"] <= 1.0
    assert result["label"] == "spam"
    assert result["risk_level"] in {"FAIBLE", "MOYEN", "ELEVE"}
    assert 1 <= len(result["reasons"]) <= 10
    assert all(len(reason) <= 300 for reason in result["reasons"])
    assert len(result["signals"]) <= 10
    assert result["engine"] == ENGINE_NAME


def test_analyze_message_without_signal_still_has_one_reason():
    result = analyze_message("Bonjour, je rentre ce soir.")

    assert result["label"] == "legit"
    assert result["risk_level"] == "FAIBLE"
    assert result["score"] == 0.0
    assert result["signals"] == []
    assert len(result["reasons"]) == 1
    assert result["reasons"][0]


def test_analyze_message_never_echoes_raw_text():
    secret = "MOTIF_UNIQUE_NE_DOIT_PAS_APPARAITRE"
    result = analyze_message(f"Bonjour {secret}, à demain.")

    assert secret not in str(result)
