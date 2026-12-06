"""Point d'entrée du backend AntiArnaque.

Développement :
    python app.py

Production / démonstration (WSGI) :
    waitress-serve --host 0.0.0.0 --port 5000 app:app
"""

from __future__ import annotations

from antiarnaque import create_app

app = create_app()


if __name__ == "__main__":
    app.run(
        host=app.config["HOST"],
        port=app.config["PORT"],
        debug=app.config["DEBUG"],
    )
