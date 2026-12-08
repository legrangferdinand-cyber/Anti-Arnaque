from __future__ import annotations

from antiarnaque import create_app

BASE_CONFIG = {"TESTING": True, "ANALYSIS_ENGINE": "heuristic"}


def _client(**overrides):
    config = dict(BASE_CONFIG)
    config.update(overrides)
    return create_app(config).test_client()


def _post_json(client, payload, content_type="application/json"):
    return client.post("/api/analyze", json=payload, content_type=content_type)


def _post_raw(client, data, content_type="application/json"):
    return client.post("/api/analyze", data=data, content_type=content_type)


def _assert_error(response, status: int, code: str) -> None:
    assert response.status_code == status
    assert response.content_type == "application/json; charset=utf-8"
    assert response.headers["Cache-Control"] == "no-store"

    payload = response.get_json()
    assert set(payload) == {"error", "code", "details"}
    assert isinstance(payload["error"], str) and payload["error"]
    assert payload["code"] == code
    assert payload["details"] is None


def test_analyze_spam_message_returns_contract_response():
    response = _client().post(
        "/api/analyze",
        json={
            "message": "Félicitations, vous avez gagné 500 000 FCFA. Envoyez le code de validation."
        },
    )

    assert response.status_code == 200
    assert response.content_type == "application/json; charset=utf-8"
    assert response.headers["Cache-Control"] == "no-store"

    payload = response.get_json()
    assert "error" not in payload
    assert set(payload) == {
        "score",
        "label",
        "risk_level",
        "reasons",
        "signals",
        "engine",
    }
    assert 0.0 <= payload["score"] <= 1.0
    assert payload["label"] == "spam"
    assert payload["risk_level"] in {"FAIBLE", "MOYEN", "ELEVE"}
    assert payload["engine"] == "heuristique"
    assert 1 <= len(payload["reasons"]) <= 10
    assert all(isinstance(reason, str) and reason.strip() for reason in payload["reasons"])
    assert isinstance(payload["signals"], list)
    assert len(payload["signals"]) <= 10
    assert all(isinstance(signal, str) for signal in payload["signals"])


def test_analyze_legit_message_returns_low_risk():
    response = _client().post(
        "/api/analyze",
        json={"message": "Bonjour papa, je rentre ce soir après le travail."},
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["label"] == "legit"
    assert payload["risk_level"] == "FAIBLE"
    assert payload["score"] < 0.40
    assert payload["engine"] == "heuristique"
    assert payload["reasons"]


def test_analyze_rejects_empty_and_blank_message():
    _assert_error(_post_json(_client(), {"message": ""}), 400, "invalid_message")
    _assert_error(_post_json(_client(), {"message": "   "}), 400, "invalid_message")
    _assert_error(_post_json(_client(), {}), 400, "invalid_message")
    _assert_error(_post_json(_client(), {"message": 12}), 400, "invalid_message")


def test_analyze_rejects_message_longer_than_limit():
    client = _client(MAX_MESSAGE_LENGTH=5)

    _assert_error(_post_json(client, {"message": "123456"}), 400, "message_too_long")


def test_analyze_rejects_malformed_json():
    response = _post_raw(_client(), "{", content_type="application/json")
    _assert_error(response, 400, "invalid_json")


def test_analyze_rejects_non_json_content_type():
    response = _client().post(
        "/api/analyze",
        data='{"message": "test"}',
        content_type="text/plain",
    )
    _assert_error(response, 415, "unsupported_media_type")


def test_analyze_rejects_payload_too_large():
    client = _client(MAX_CONTENT_LENGTH=64)
    response = client.post(
        "/api/analyze",
        data='{"message": "' + ("a" * 200) + '"}',
        content_type="application/json",
    )
    _assert_error(response, 413, "payload_too_large")
