from __future__ import annotations

import re

from antiarnaque import create_app
from antiarnaque.conseils import CONSEILS_VERSION

_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _client():
    return create_app({"TESTING": True, "ANALYSIS_ENGINE": "heuristic"}).test_client()


def _assert_non_empty_string(value):
    assert isinstance(value, str)
    assert value.strip()


def test_conseils_returns_contract_response():
    response = _client().get("/api/conseils")

    assert response.status_code == 200
    assert response.content_type == "application/json; charset=utf-8"
    assert response.headers["Cache-Control"] == "public, max-age=3600"

    payload = response.get_json()
    assert set(payload) == {"version", "conseils"}
    assert payload["version"] == CONSEILS_VERSION
    assert isinstance(payload["conseils"], list)
    assert 1 <= len(payload["conseils"]) <= 20


def test_conseils_are_complete_and_have_stable_ids():
    conseils = _client().get("/api/conseils").get_json()["conseils"]

    assert len(conseils) == 7

    ids = [conseil["id"] for conseil in conseils]
    assert len(ids) == len(set(ids)), "les identifiants doivent être uniques"

    for conseil in conseils:
        assert {"id", "titre", "texte"} <= set(conseil)
        assert _SLUG.fullmatch(conseil["id"]), conseil["id"]

        _assert_non_empty_string(conseil["id"])
        _assert_non_empty_string(conseil["titre"])
        _assert_non_empty_string(conseil["texte"])

        if "categorie" in conseil:
            _assert_non_empty_string(conseil["categorie"])


def test_conseils_cover_required_themes():
    categories = {
        conseil.get("categorie")
        for conseil in _client().get("/api/conseils").get_json()["conseils"]
    }

    assert {"code", "lien", "paiement", "urgence"} <= categories
