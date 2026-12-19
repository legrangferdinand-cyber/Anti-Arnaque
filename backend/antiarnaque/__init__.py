"""Factory Flask du backend AntiArnaque."""

from __future__ import annotations

from flask import Flask

from .api import api_bp, register_error_handlers
from .config import Config, validate_config
from .storage import InMemoryReportStorage

__version__ = Config.APP_VERSION


def create_app(config_overrides: dict | None = None) -> Flask:
    """Construit une instance Flask configurée.

    Args:
        config_overrides: dictionnaire de surcharge (tests, commandes dédiées).
    """
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)

    if config_overrides:
        app.config.update(config_overrides)

    validate_config(app.config)

    # Les réponses JSON doivent conserver les accents (ex. "élevé").
    app.json.ensure_ascii = False

    app.register_blueprint(api_bp)
    register_error_handlers(app)

    # Stockage de développement ; C branchera Firestore via cette extension.
    app.extensions["report_storage"] = InMemoryReportStorage()

    return app
