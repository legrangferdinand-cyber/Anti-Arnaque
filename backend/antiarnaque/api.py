"""Routes API REST et gestion des erreurs JSON."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, Flask, Response, current_app, jsonify, request
from werkzeug.exceptions import HTTPException, MethodNotAllowed

from .analyzer import active_engine_name, analyze_message
from .conseils import get_conseils

api_bp = Blueprint("api", __name__, url_prefix="/api")

# Routes dont les réponses ne doivent jamais être mises en cache.
_NO_STORE_PATHS = frozenset({"/api/analyze", "/api/reports"})

# Codes et messages des erreurs HTTP gérées globalement.
# Les erreurs métier (message vide, hash invalide, etc.) sont renvoyées
# explicitement par leurs routes avec le même format.
_HTTP_ERRORS: dict[int, tuple[str, str]] = {
    400: ("invalid_json", "Le corps de la requête doit être un objet JSON valide."),
    404: ("not_found", "La route demandée n'existe pas."),
    405: (
        "method_not_allowed",
        "La méthode HTTP n'est pas autorisée pour cette route.",
    ),
    413: ("payload_too_large", "Le corps de la requête dépasse la limite autorisée."),
    415: (
        "unsupported_media_type",
        "Le Content-Type doit être application/json.",
    ),
    429: ("rate_limited", "Trop de requêtes. Réessayez plus tard."),
    500: ("internal_error", "Une erreur interne est survenue."),
}


def json_response(payload: dict[str, Any], status: int = 200) -> Response:
    """Sérialise une réponse JSON avec le Content-Type du contrat."""
    response = jsonify(payload)
    response.status_code = status
    response.headers["Content-Type"] = "application/json; charset=utf-8"
    return response


def error_response(
    message: str,
    code: str,
    status: int,
    details: Any | None = None,
) -> Response:
    """Construit une erreur au format uniforme du contrat."""
    return json_response(
        {"error": message, "code": code, "details": details},
        status=status,
    )


def _no_store(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    return response


def _cache_public(response: Response, max_age: int = 3600) -> Response:
    """En-tête de cache du contrat pour les contenus statiques publics."""
    response.headers["Cache-Control"] = f"public, max-age={max_age}"
    return response


@api_bp.get("/health")
def health() -> Response:
    """Vérifie que l'API répond et expose la version du contrat."""
    return _no_store(
        json_response(
            {
                "status": "ok",
                "version": current_app.config["APP_VERSION"],
                "contract_version": current_app.config["CONTRACT_VERSION"],
                "engine": active_engine_name(
                    current_app.config.get("ANALYSIS_ENGINE", "auto")
                ),
            }
        )
    )


def _analyze_error(message: str, code: str, status: int) -> Response:
    """Erreur de validation de /api/analyze, avec en-tête de cache du contrat."""
    return _no_store(error_response(message, code, status))


@api_bp.post("/analyze")
def analyze() -> Response:
    """Analyse un SMS et renvoie un score indicatif au format contrat."""
    payload = request.get_json(silent=False)

    if not isinstance(payload, dict):
        return _analyze_error(
            "Le corps de la requête doit être un objet JSON valide.",
            "invalid_json",
            400,
        )

    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        return _analyze_error(
            "Le champ 'message' est obligatoire et ne doit pas être vide.",
            "invalid_message",
            400,
        )

    max_length = int(current_app.config["MAX_MESSAGE_LENGTH"])
    if len(message) > max_length:
        return _analyze_error(
            f"Le message dépasse la longueur maximale de {max_length} caractères.",
            "message_too_long",
            400,
        )

    return _no_store(json_response(analyze_message(message)))


@api_bp.get("/conseils")
def conseils() -> Response:
    """Renvoie la liste versionnée des conseils de prévention."""
    return _cache_public(json_response(get_conseils()))


def _handle_http_exception(error: HTTPException) -> Response:
    status = error.code or 500
    code, message = _HTTP_ERRORS.get(
        status,
        ("internal_error", "Une erreur interne est survenue."),
    )

    if status >= 500:
        current_app.logger.error("Erreur HTTP %s sur %s", status, request.path)

    response = error_response(message, code, status)
    if request.path in _NO_STORE_PATHS:
        _no_store(response)
    if isinstance(error, MethodNotAllowed) and error.valid_methods:
        response.headers["Allow"] = ", ".join(error.valid_methods)
    return response


def register_error_handlers(app: Flask) -> None:
    """Enregistre les handlers qui garantissent des erreurs JSON."""
    for status in _HTTP_ERRORS:
        app.register_error_handler(status, _handle_http_exception)
