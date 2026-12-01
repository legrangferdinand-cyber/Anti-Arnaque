from __future__ import annotations


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "ok"
    assert body["engine"] == "heuristique-backend"


def test_analyze_requires_json(client):
    response = client.post("/api/analyze", data="pas du json", content_type="text/plain")
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_analyze_requires_message(client):
    assert client.post("/api/analyze", json={}).status_code == 400
    assert client.post("/api/analyze", json={"message": "   "}).status_code == 400


def test_analyze_rejects_too_long_message(client):
    response = client.post("/api/analyze", json={"message": "a" * 5001})
    assert response.status_code == 400


def test_analyze_legitimate_message(client):
    response = client.post(
        "/api/analyze", json={"message": "Rendez-vous demain à 18h pour le match."}
    )
    assert response.status_code == 200
    body = response.get_json()
    assert body["risk_level"] == "FAIBLE"
    assert body["label"] == "legit"
    assert 0.0 <= body["score"] <= 1.0
    assert body["reasons"]
    assert body["engine"] == "heuristique-backend"
    assert response.headers["Cache-Control"] == "no-store"


def test_analyze_scam_message(client):
    message = (
        "FÉLICITATIONS ! Vous avez gagné 500 000 FCFA. "
        "Envoyez le code de validation reçu par SMS et payez les frais via "
        "mobile money maintenant, sinon votre compte sera bloqué. "
        "https://bit.ly/arnaque"
    )
    response = client.post("/api/analyze", json={"message": message})
    assert response.status_code == 200
    body = response.get_json()

    assert body["score"] >= 0.75
    assert body["risk_level"] == "ELEVE"
    assert body["label"] == "spam"
    assert len(body["reasons"]) >= 3
    assert any("gagn" in signal for signal in body["signals"])
    assert "Félicitations" not in str(body)  # le message brut n'est pas renvoyé
    assert any("gain" in reason for reason in body["reasons"])


def test_analyze_is_deterministic(client):
    payload = {"message": "Urgent : votre compte est suspendu, payez maintenant."}
    first = client.post("/api/analyze", json=payload).get_json()
    second = client.post("/api/analyze", json=payload).get_json()
    assert first == second


def test_analyze_falls_back_when_model_missing(tmp_path):
    from antiarnaque import create_app

    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "reports.db"),
            "ANALYSIS_ENGINE": "auto",
            "MODEL_PATH": str(tmp_path / "absent.joblib"),
        }
    )
    response = app.test_client().post(
        "/api/analyze", json={"message": "Bonjour, à demain."}
    )
    assert response.status_code == 200
    assert response.get_json()["engine"] == "heuristique-backend"
