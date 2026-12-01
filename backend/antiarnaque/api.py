"""Endpoints HTTP conformes à docs/API_CONTRACT.md."""

from __future__ import annotations

import re
import time

from flask import Blueprint, current_app, jsonify, request

from . import __version__, storage

bp = Blueprint("api", __name__)

HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")
MAX_REASON_LENGTH = 300


def _error(message: str, status: int):
    return jsonify({"error": message}), status


def _parse_score(raw) -> float | None:
    """Accepte une probabilité 0–1 ou un pourcentage 0–100 (comme le client Android)."""
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    score = float(raw)
    if score != score:  # NaN
        return None
    if score > 1.0:
        score /= 100.0
    if not 0.0 <= score <= 1.0:
        return None
    return round(score, 4)


@bp.after_request
def _no_store(response):
    # Les messages analysés ne doivent pas être mis en cache par un proxy.
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/health")
def health():
    analyzer = current_app.extensions["analyzer"]
    return jsonify(
        {
            "status": "ok",
            "version": __version__,
            "engine": analyzer.engine_name,
        }
    )


@bp.post("/api/analyze")
def analyze():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("Corps JSON invalide ou manquant.", 400)

    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        return _error(
            "Le champ 'message' est obligatoire et ne doit pas être vide.", 400
        )

    message = message.strip()
    max_length = current_app.config["MAX_MESSAGE_LENGTH"]
    if len(message) > max_length:
        return _error(
            f"Le message dépasse la longueur maximale de {max_length} caractères.",
            400,
        )

    result = current_app.extensions["analyzer"].analyze(message)
    return jsonify(result.to_dict()), 200


@bp.post("/api/reports")
def create_report():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("Corps JSON invalide ou manquant.", 400)

    message_hash = payload.get("message_hash")
    if not isinstance(message_hash, str) or not HASH_PATTERN.fullmatch(
        message_hash.strip().lower()
    ):
        return _error(
            "Le champ 'message_hash' doit être une empreinte SHA-256 hexadécimale "
            "de 64 caractères.",
            400,
        )

    score = _parse_score(payload.get("score"))
    if score is None:
        return _error(
            "Le champ 'score' doit être un nombre entre 0 et 1 "
            "(ou un pourcentage entre 0 et 100).",
            400,
        )

    reason = payload.get("reason", "")
    if reason is None:
        reason = ""
    if not isinstance(reason, str):
        return _error("Le champ 'reason' doit être une chaîne de caractères.", 400)
    reason = reason.strip()[:MAX_REASON_LENGTH]

    timestamp = payload.get("timestamp")
    if timestamp is None:
        timestamp = int(time.time() * 1000)
    elif isinstance(timestamp, bool) or not isinstance(timestamp, int):
        return _error(
            "Le champ 'timestamp' doit être un entier (millisecondes Unix).", 400
        )
    if timestamp < 0:
        return _error("Le champ 'timestamp' ne peut pas être négatif.", 400)

    report_id = storage.insert_report(
        message_hash=message_hash.strip().lower(),
        score=score,
        reason=reason,
        timestamp=timestamp,
    )
    return jsonify({"ok": True, "id": report_id}), 201


@bp.get("/api/reports/stats")
def stats():
    """Agrégats anonymes, utiles pour un tableau de bord ou une démonstration."""
    return jsonify(storage.report_stats()), 200
