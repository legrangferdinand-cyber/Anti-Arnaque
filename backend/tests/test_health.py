from __future__ import annotations

from antiarnaque import __version__, create_app


def _client():
    app = create_app({"TESTING": True, "ANALYSIS_ENGINE": "heuristic"})
    return app.test_client()


def test_health_returns_contract_response():
    response = _client().get("/api/health")

    assert response.status_code == 200
    assert response.content_type == "application/json; charset=utf-8"
    assert response.headers["Cache-Control"] == "no-store"

    payload = response.get_json()
    assert payload == {
        "status": "ok",
        "version": __version__,
        "contract_version": "1.0",
        "engine": "heuristique",
    }
    assert "error" not in payload
