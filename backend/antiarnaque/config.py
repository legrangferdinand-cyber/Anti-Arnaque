"""Configuration du backend, surchargeable par variables d'environnement."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Charge backend/.env s'il existe (sans écraser les variables déjà définies).
load_dotenv(BASE_DIR / ".env")


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_path(value: str | None, default: str) -> str:
    """Résout un chemin relatif par rapport au dossier backend/."""
    raw = value.strip() if value and value.strip() else default
    if not raw:
        return ""
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    return str(path.resolve())


class Config:
    BASE_DIR = str(BASE_DIR)

    DATABASE_PATH = _resolve_path(
        os.getenv("DATABASE_PATH"), "data/reports.db"
    )
    MODEL_PATH = _resolve_path(os.getenv("MODEL_PATH"), "")

    # "auto" : utilise le modèle ML s'il existe et est chargeable, sinon l'heuristique.
    # "heuristic" : force l'heuristique explicable.
    # "ml" : impose le modèle ML (démarrage en erreur s'il est indisponible).
    ANALYSIS_ENGINE = os.getenv("ANALYSIS_ENGINE", "auto").strip().lower()
    ENGINE_NAME = os.getenv("ENGINE_NAME", "").strip()

    MAX_MESSAGE_LENGTH = int(os.getenv("MAX_MESSAGE_LENGTH", "5000"))
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", str(16 * 1024)))

    HOST = os.getenv("HOST", "0.0.0.0")
    PORT = int(os.getenv("PORT", "5000"))
    DEBUG = _as_bool(os.getenv("FLASK_DEBUG"), False)
