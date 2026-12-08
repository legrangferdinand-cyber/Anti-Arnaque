from __future__ import annotations

import pytest

from antiarnaque import __version__, create_app


def test_create_app_returns_configured_flask_app():
    app = create_app({"TESTING": True, "ANALYSIS_ENGINE": "heuristic"})

    assert app.name == "antiarnaque"
    assert app.config["TESTING"] is True
    assert app.config["APP_VERSION"] == __version__
    assert app.config["CONTRACT_VERSION"] == "1.0"
    assert app.config["MAX_MESSAGE_LENGTH"] > 0
    assert app.config["MAX_CONTENT_LENGTH"] > 0
    assert app.json.ensure_ascii is False


def test_overrides_are_applied():
    app = create_app(
        {
            "TESTING": True,
            "MAX_MESSAGE_LENGTH": 123,
            "MAX_CONTENT_LENGTH": 2048,
            "PORT": 5055,
            "ANALYSIS_ENGINE": "heuristic",
        }
    )

    assert app.config["MAX_MESSAGE_LENGTH"] == 123
    assert app.config["MAX_CONTENT_LENGTH"] == 2048
    assert app.config["PORT"] == 5055
    assert app.config["ANALYSIS_ENGINE"] == "heuristic"


def test_invalid_analysis_engine_is_rejected():
    with pytest.raises(ValueError, match="ANALYSIS_ENGINE"):
        create_app({"TESTING": True, "ANALYSIS_ENGINE": "magique"})


def test_invalid_limits_are_rejected():
    with pytest.raises(ValueError, match="MAX_MESSAGE_LENGTH"):
        create_app(
            {
                "TESTING": True,
                "ANALYSIS_ENGINE": "heuristic",
                "MAX_MESSAGE_LENGTH": 0,
            }
        )
    with pytest.raises(ValueError, match="MAX_CONTENT_LENGTH"):
        create_app(
            {
                "TESTING": True,
                "ANALYSIS_ENGINE": "heuristic",
                "MAX_CONTENT_LENGTH": 0,
            }
        )
