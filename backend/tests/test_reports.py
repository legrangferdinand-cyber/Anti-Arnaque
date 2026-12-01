from __future__ import annotations


def _report(message_hash: str, **overrides) -> dict:
    payload = {
        "message_hash": message_hash,
        "score": 0.93,
        "reason": "Promesse de gain inhabituelle",
        "timestamp": 1763920000000,
    }
    payload.update(overrides)
    return payload


def test_report_is_stored(client, valid_hash):
    response = client.post("/api/reports", json=_report(valid_hash))
    assert response.status_code == 201
    body = response.get_json()
    assert body["ok"] is True
    assert isinstance(body["id"], int)

    stats = client.get("/api/reports/stats").get_json()
    assert stats["total"] == 1
    assert stats["unique_hashes"] == 1
    assert stats["average_score"] == 0.93


def test_report_accepts_uppercase_hash(client):
    payload = _report("A" * 64)
    assert client.post("/api/reports", json=payload).status_code == 201
    stats = client.get("/api/reports/stats").get_json()
    assert stats["total"] == 1


def test_report_rejects_invalid_hash(client):
    for invalid in ("", "abc", "z" * 64, "a" * 63, "a" * 65, None, 42):
        response = client.post("/api/reports", json=_report(invalid))
        assert response.status_code == 400, invalid


def test_report_converts_percentage_score(client, valid_hash):
    response = client.post(
        "/api/reports", json=_report(valid_hash, score=93, timestamp=None)
    )
    assert response.status_code == 201
    assert client.get("/api/reports/stats").get_json()["average_score"] == 0.93


def test_report_rejects_invalid_score(client, valid_hash):
    for invalid in (-1, 101, "0.9", None, True):
        response = client.post(
            "/api/reports", json=_report(valid_hash, score=invalid)
        )
        assert response.status_code == 400, invalid


def test_report_rejects_invalid_timestamp(client, valid_hash):
    for invalid in (-1, "hier", 1.5, True):
        response = client.post(
            "/api/reports", json=_report(valid_hash, timestamp=invalid)
        )
        assert response.status_code == 400, invalid


def test_report_deduplicates_stats_but_keeps_rows(client, valid_hash):
    assert client.post("/api/reports", json=_report(valid_hash)).status_code == 201
    assert client.post("/api/reports", json=_report(valid_hash)).status_code == 201

    stats = client.get("/api/reports/stats").get_json()
    assert stats["total"] == 2
    assert stats["unique_hashes"] == 1


def test_stats_empty_database(client):
    stats = client.get("/api/reports/stats").get_json()
    assert stats == {
        "total": 0,
        "unique_hashes": 0,
        "average_score": None,
        "last_received_at": None,
    }


def test_reports_require_json(client):
    response = client.post("/api/reports", data="x", content_type="text/plain")
    assert response.status_code == 400
