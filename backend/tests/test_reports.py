from __future__ import annotations

import time

import pytest

from antiarnaque import create_app

BASE_CONFIG = {"TESTING": True, "ANALYSIS_ENGINE": "heuristic"}
VALID_HASH = "A" * 64


class RecordingStorage:
    """Double de stockage pour vérifier ce qui est réellement conservé."""

    def __init__(self) -> None:
        self.reports = []

    def save(self, report):
        self.reports.append(report)
        return f"report_test_{len(self.reports)}"


def _app(**overrides):
    config = dict(BASE_CONFIG)
    config.update(overrides)
    return create_app(config)


def _client(**overrides):
    return _app(**overrides).test_client()


def _payload(**overrides):
    payload = {
        "message_hash": VALID_HASH,
        "score": 0.5,
        "reason": "Promesse de gain inhabituelle",
        "timestamp": 1763920000000,
    }
    payload.update(overrides)
    return payload


def _assert_error(response, status: int, code: str) -> None:
    assert response.status_code == status
    assert response.content_type == "application/json; charset=utf-8"
    assert response.headers["Cache-Control"] == "no-store"

    payload = response.get_json()
    assert set(payload) == {"error", "code", "details"}
    assert isinstance(payload["error"], str) and payload["error"]
    assert payload["code"] == code
    assert payload["details"] is None


def test_valid_report_returns_201_and_stores_only_anonymized_data():
    app = _app()
    storage = RecordingStorage()
    app.extensions["report_storage"] = storage

    response = app.test_client().post("/api/reports", json=_payload())

    assert response.status_code == 201
    assert response.content_type == "application/json; charset=utf-8"
    assert response.headers["Cache-Control"] == "no-store"

    payload = response.get_json()
    assert payload == {"ok": True, "id": "report_test_1"}

    assert len(storage.reports) == 1
    saved = storage.reports[0]
    assert saved.message_hash == "a" * 64
    assert saved.score == 0.5
    assert saved.reason == "Promesse de gain inhabituelle"
    assert saved.timestamp == 1763920000000
    assert set(saved.__dataclass_fields__) == {
        "message_hash",
        "score",
        "reason",
        "timestamp",
    }


def test_report_defaults_reason_and_timestamp():
    app = _app()
    storage = RecordingStorage()
    app.extensions["report_storage"] = storage
    payload = _payload()
    del payload["reason"]
    del payload["timestamp"]

    before = int(time.time() * 1000)
    response = app.test_client().post("/api/reports", json=payload)
    after = int(time.time() * 1000)

    assert response.status_code == 201
    saved = storage.reports[0]
    assert saved.reason == ""
    assert before <= saved.timestamp <= after


@pytest.mark.parametrize("score", [0.0, 0.5, 1.0, 1])
def test_report_accepts_scores_between_0_and_1(score):
    response = _client().post("/api/reports", json=_payload(score=score))
    assert response.status_code == 201


@pytest.mark.parametrize("score", [-0.1, 93, 101, "0.9", True, False, None])
def test_report_rejects_invalid_scores(score):
    response = _client().post("/api/reports", json=_payload(score=score))
    _assert_error(response, 400, "invalid_score")


@pytest.mark.parametrize(
    "message_hash",
    ["a" * 63, "a" * 65, "g" * 64, 123, None],
)
def test_report_rejects_invalid_hashes(message_hash):
    response = _client().post("/api/reports", json=_payload(message_hash=message_hash))
    _assert_error(response, 400, "invalid_hash")


def test_report_rejects_missing_hash():
    payload = _payload()
    del payload["message_hash"]
    _assert_error(_client().post("/api/reports", json=payload), 400, "invalid_hash")


@pytest.mark.parametrize("timestamp", [-1, "0", True, 1.5, None])
def test_report_rejects_invalid_timestamps(timestamp):
    response = _client().post("/api/reports", json=_payload(timestamp=timestamp))
    _assert_error(response, 400, "invalid_timestamp")


@pytest.mark.parametrize("reason", ["a" * 301, 123, None])
def test_report_rejects_invalid_reasons(reason):
    response = _client().post("/api/reports", json=_payload(reason=reason))
    _assert_error(response, 400, "invalid_reason")


def test_report_accepts_reason_of_exactly_300_characters():
    response = _client().post("/api/reports", json=_payload(reason="a" * 300))
    assert response.status_code == 201


@pytest.mark.parametrize("field", ["message", "texte", "text", "content"])
def test_report_rejects_raw_message_fields(field):
    payload = _payload()
    payload[field] = "contenu brut interdit"
    _assert_error(
        _client().post("/api/reports", json=payload),
        400,
        "raw_message_forbidden",
    )


def test_report_rejects_malformed_json():
    response = _client().post(
        "/api/reports",
        data="{",
        content_type="application/json",
    )
    _assert_error(response, 400, "invalid_json")


def test_report_rejects_non_object_json():
    response = _client().post("/api/reports", json=["pas", "un", "objet"])
    _assert_error(response, 400, "invalid_json")


def test_report_rejects_non_json_content_type():
    response = _client().post(
        "/api/reports",
        data='{"message_hash": "x"}',
        content_type="text/plain",
    )
    _assert_error(response, 415, "unsupported_media_type")


def test_report_rejects_payload_too_large():
    response = _client(MAX_CONTENT_LENGTH=64).post(
        "/api/reports",
        data="x" * 200,
        content_type="application/json",
    )
    _assert_error(response, 413, "payload_too_large")


def test_report_accepts_duplicates():
    client = _client()
    payload = _payload()

    first = client.post("/api/reports", json=payload)
    second = client.post("/api/reports", json=payload)

    assert first.status_code == 201
    assert second.status_code == 201
    assert isinstance(first.get_json()["id"], str)
    assert isinstance(second.get_json()["id"], str)


def test_report_ignores_unknown_fields():
    payload = _payload(extra="ignoré")
    response = _client().post("/api/reports", json=payload)
    assert response.status_code == 201
