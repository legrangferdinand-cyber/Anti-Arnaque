"""Configuration du backend AntiArnaque.

Toutes les valeurs sont surchargeables par variables d'environnement ou par un
fichier `backend/.env` (non versionné). Les valeurs par défaut permettent un
démarrage local immédiat.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Charge backend/.env s'il existe, sans écraser les variables déjà définies.
load_dotenv(BASE_DIR / ".env")

VALID_ANALYSIS_ENGINES = frozenset({"auto", "heuristic", "ml"})
CONTRACT_VERSION = "1.0"


def _text(name: str, default: str, *, lower: bool = False) -> str:
    raw = os.getenv(name)
    value = raw.strip() if raw and raw.strip() else default
    return value.lower() if lower else value


def _int(name: str, default: int, *, minimum: int | None = None) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"La variable {name} doit être un entier.") from exc
    if minimum is not None and value < minimum:
        raise ValueError(
            f"La variable {name} doit être supérieure ou égale à {minimum}."
        )
    return value


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _path(name: str, default: str = "") -> str:
    """Résout un chemin relatif par rapport au dossier `backend/`."""
    raw = os.getenv(name)
    value = raw.strip() if raw and raw.strip() else default
    if not value:
        return ""
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    return str(path.resolve())


class Config:
    """Configuration Flask (chargée par `create_app`)."""

    BASE_DIR = str(BASE_DIR)
    APP_VERSION = "0.1.0"
    CONTRACT_VERSION = CONTRACT_VERSION

    # --- Serveur ---------------------------------------------------------
    HOST = _text("HOST", "0.0.0.0")
    PORT = _int("PORT", 5000, minimum=1)
    DEBUG = _bool("FLASK_DEBUG", False)

    # --- Limites / validation -------------------------------------------
    MAX_MESSAGE_LENGTH = _int("MAX_MESSAGE_LENGTH", 5000, minimum=1)
    MAX_CONTENT_LENGTH = _int("MAX_CONTENT_LENGTH", 32 * 1024, minimum=1)

    # --- IA --------------------------------------------------------------
    ANALYSIS_ENGINE = _text("ANALYSIS_ENGINE", "auto", lower=True)
    MODEL_PATH = _path("MODEL_PATH", "models/spam_model.joblib")

    # --- Firebase / Firestore (programmeur C) ---------------------------
    FIREBASE_CREDENTIALS_PATH = _path("FIREBASE_CREDENTIALS_PATH", "")
    FIREBASE_PROJECT_ID = _text("FIREBASE_PROJECT_ID", "")
    FIRESTORE_COLLECTION = _text("FIRESTORE_COLLECTION", "reports")


def validate_config(config: Mapping) -> None:
    """Vérifie les valeurs critiques, y compris celles surchargées par les tests."""
    engine = str(config.get("ANALYSIS_ENGINE", "auto")).strip().lower()
    if engine not in VALID_ANALYSIS_ENGINES:
        raise ValueError(
            "ANALYSIS_ENGINE doit valoir 'auto', 'heuristic' ou 'ml' "
            f"(reçu : {engine!r})."
        )

    max_message = int(config.get("MAX_MESSAGE_LENGTH", 0))
    if max_message < 1:
        raise ValueError("MAX_MESSAGE_LENGTH doit être supérieur à 0.")

    max_content = int(config.get("MAX_CONTENT_LENGTH", 0))
    if max_content < 1:
        raise ValueError("MAX_CONTENT_LENGTH doit être supérieur à 0.")
