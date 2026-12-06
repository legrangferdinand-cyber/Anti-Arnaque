from __future__ import annotations

from flask import jsonify, request

from antiarnaque import create_app

BASE_CONFIG = {"TESTING": True, "ANALYSIS_ENGINE": "heuristic"}


def _make_client(**overrides):
    config = dict(BASE_CONFIG)
    config.update(overrides)
    return create_app(config).test_client()


def _add_json_route(app):
    @app.post("/_json")
    def echo_json():
        return jsonify(request.get_json())

    return app


def _assert_error(response, status: int, code: str) -> None:
    assert response.status_code == status
    assert response.content_type == "application/json; charset=utf-8"

    payload = response.get_json()
    assert set(payload) == {"error", "code", "details"}
    assert isinstance(payload["error"], str) and payload["error"]
    assert payload["code"] == code
    assert payload["details"] is None


def test_unknown_route_returns_json_404():
    response = _make_client().get("/api/inconnue")
    _assert_error(response, 404, "not_found")


def test_wrong_method_returns_json_405_with_allow_header():
    response = _make_client().post("/api/health")
    _assert_error(response, 405, "method_not_allowed")
    assert "GET" in response.headers["Allow"]


def test_malformed_json_returns_invalid_json():
    app = _add_json_route(create_app(dict(BASE_CONFIG)))
    response = app.test_client().post(
        "/_json",
        data="{",
        content_type="application/json",
    )
    _assert_error(response, 400, "invalid_json")


def test_non_json_content_type_returns_415():
    app = _add_json_route(create_app(dict(BASE_CONFIG)))
    response = app.test_client().post(
        "/_json",
        data='{"message": "test"}',
        content_type="text/plain",
    )
    _assert_error(response, 415, "unsupported_media_type")


def test_payload_too_large_returns_413():
    app = _add_json_route(
        create_app({**BASE_CONFIG, "MAX_CONTENT_LENGTH": 64})
    )
    response = app.test_client().post(
        "/_json",
        data='{"x": "' + "a" * 200 + '"}',
        content_type="application/json",
    )
    _assert_error(response, 413, "payload_too_large")


def test_unhandled_exception_returns_json_500_without_details():
    app = create_app(
        {
            **BASE_CONFIG,
            "TESTING": False,
            "PROPAGATE_EXCEPTIONS": False,
        }
    )

    @app.get("/_boom")
    def boom():
        raise RuntimeError("secret interne")

    response = app.test_client().get("/_boom")

    _assert_error(response, 500, "internal_error")
    assert "secret interne" not in response.get_data(as_text=True)
