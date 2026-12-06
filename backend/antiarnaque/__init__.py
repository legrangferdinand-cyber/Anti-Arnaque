"""Factory Flask du backend AntiArnaque.

A1 : squelette uniquement (factory + configuration). Les routes métier
(`/api/health`, `/api/analyze`, `/api/reports`, `/api/conseils`) et la gestion
d'erreurs JSON arrivent dans les étapes suivantes.
"""

from __future__ import annotations

from flask import Flask

from .config import Config, validate_config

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

    return app
