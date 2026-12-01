"""Backend Flask de l'application Anti-Arnaque."""

from __future__ import annotations

import logging

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from . import storage
from .analyzer import build_analyzer
from .config import Config

__version__ = "0.1.0"


def create_app(config_overrides: dict | None = None) -> Flask:
    """Construit l'application Flask (factory utilisée par les tests et le serveur)."""
    app = Flask(__name__)
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)

    # Les réponses doivent conserver les accents (ex. "élevé", "récompense").
    app.json.ensure_ascii = False

    logging.basicConfig(
        level=logging.DEBUG if app.config.get("DEBUG") else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    storage.init_app(app)
    app.extensions["analyzer"] = build_analyzer(app.config)

    from .api import bp as api_bp

    app.register_blueprint(api_bp)

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        return (
            jsonify({"error": error.description, "status": error.code}),
            error.code,
        )

    @app.get("/")
    def index():
        return jsonify(
            {
                "name": "anti-arnaque-backend",
                "version": __version__,
                "endpoints": ["/health", "/api/analyze", "/api/reports"],
            }
        )

    return app
