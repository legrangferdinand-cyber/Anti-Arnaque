from __future__ import annotations

import pytest

from antiarnaque import create_app


@pytest.fixture()
def app(tmp_path):
    """Application isolée : base SQLite temporaire, heuristique forcée."""
    return create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "reports.db"),
            "ANALYSIS_ENGINE": "heuristic",
            "MAX_MESSAGE_LENGTH": 5000,
        }
    )


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def valid_hash() -> str:
    return "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
