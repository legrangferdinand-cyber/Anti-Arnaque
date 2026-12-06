"""Routes API REST et gestion des erreurs JSON."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, Flask, Response, current_app, jsonify, request
from werkzeug.exceptions import HTTPException, MethodNotAllowed

api_bp = Blueprint("api", __name__, url_prefix="/api")

# Codes et messages des erreurs HTTP gérées globalement.
# Les erreurs métier (message vide, hash invalide, etc.) seront renvoyées
# explicitement par leurs routes respectives avec le même format.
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


@api_bp.get("/health")
def health() -> Response:
    """Vérifie que l'API répond et expose la version du contrat."""
    response = json_response(
        {
            "status": "ok",
            "version": current_app.config["APP_VERSION"],
            "contract_version": current_app.config["CONTRACT_VERSION"],
            # A2 : aucun analyseur n'est encore branché. A3 renseignera le
            # moteur réellement actif (heuristique ou TF-IDF + Naive Bayes).
            "engine": None,
        }
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def _handle_http_exception(error: HTTPException) -> Response:
    status = error.code or 500
    code, message = _HTTP_ERRORS.get(
        status,
        ("internal_error", "Une erreur interne est survenue."),
    )

    if status >= 500:
        current_app.logger.error("Erreur HTTP %s sur %s", status, request.path)

    response = error_response(message, code, status)
    if isinstance(error, MethodNotAllowed) and error.valid_methods:
        response.headers["Allow"] = ", ".join(error.valid_methods)
    return response


def register_error_handlers(app: Flask) -> None:
    """Enregistre les handlers qui garantissent des erreurs JSON."""
    for status in _HTTP_ERRORS:
        app.register_error_handler(status, _handle_http_exception)
