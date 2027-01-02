"""Tests du dataset synthétique et du prétraitement partagé (programmeur B1)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from antiarnaque.analyzer import preprocess

BACKEND_DIR = Path(__file__).resolve().parents[1]
SYNTHETIC_PATH = BACKEND_DIR / "synthetic_examples.json"


def test_synthetic_examples_are_identified_and_sensitive_free():
    payload = json.loads(SYNTHETIC_PATH.read_text(encoding="utf-8"))
    assert payload["source"]
    assert "synthétique" in payload["source"].lower()
    assert payload["license"]

    labels = set()
    for item in payload["examples"]:
        assert set(item) == {"label", "text"}
        assert item["label"] in {"spam", "ham"}
        assert item["text"].strip()
        # Aucun numéro de téléphone ni URL réel dans les exemples locaux.
        assert not re.search(r"\b0[1-9](?:[\s.-]?\d{2}){4}\b", item["text"])
        assert "http://exemple.invalid" in item["text"] or "http://" not in item["text"]
        labels.add(item["label"])
    assert labels == {"spam", "ham"}


def test_preprocess_preserves_high_value_signals():
    message = (
        "FÉLICITATIONS ! Gagnez 500 000 FCFA urgent, cliquez "
        "http://exemple.invalid/gain et envoyez le code 4821 au 06 12 34 56 78."
    )
    prepared = preprocess(message)

    assert "__URL__" in prepared
    assert "__MONTANT__" in prepared
    assert "__CODE__" in prepared
    assert "__NUMERO__" in prepared
    assert "félicitations" in prepared
    assert "urgent" in prepared
    assert "code" in prepared
    assert prepared == preprocess(message)


def test_preprocess_does_not_leak_secret_entities():
    prepared = preprocess("Code 1234 pour le 06 11 22 33 44 sur www.exemple.invalid")
    assert "1234" not in prepared
    assert "06 11 22 33 44" not in prepared
    assert "www.exemple.invalid" not in prepared
