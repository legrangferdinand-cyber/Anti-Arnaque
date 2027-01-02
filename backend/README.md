# Backend AntiArnaque (Flask)

Backend de l'application AntiArnaque. Il expose l'API REST consommée par l'app Android, conformément au contrat figé.

## Références

- **Contrat API (source de vérité)** : [`../docs/API_CONTRACT.md`](../docs/API_CONTRACT.md) — v1.0, gelé.
- **Cahier des charges** : `Cahier_des_charges_AntiArnaque.pdf` (racine du dépôt).
- **Modèle IA** : [`../docs/MODELE_IA.md`](../docs/MODELE_IA.md).
- **Intégration Firebase** : [`../docs/INTEGRATION_FIREBASE.md`](../docs/INTEGRATION_FIREBASE.md).
- **Passation B/C** : [`../docs/HANDOFF_BACKEND_B_C.md`](../docs/HANDOFF_BACKEND_B_C.md) — interfaces à conserver et non-régression.

> Les noms de routes et les champs JSON suivent le contrat Android existant (`/api/analyze`, `/api/reports`, `score` 0.0–1.0, etc.). Ne pas renommer sans mettre à jour le contrat et l'app.

## État d'avancement (A)

- [x] A0 — Contrat API gelé (`docs/API_CONTRACT.md`).
- [x] A1 — Squelette Flask (`create_app()`, config, `.env`).
- [x] A2 — `GET /api/health` + gestionnaire d'erreurs JSON.
- [x] A3 — `POST /api/analyze` (validation stricte + moteur heuristique).
- [x] A4 — `POST /api/reports` (validation stricte + stockage en mémoire).
- [x] A5 — `GET /api/conseils` (contenu statique versionné).
- [x] B — Modèle TF-IDF + MultinomialNB (`tfidf+nnb`), entraînement, métriques et repli heuristique (même contrat).
- [ ] C — Remplacer le stockage mémoire par Firestore (même contrat).

## Endpoints implémentés

| Méthode | Route | Rôle | Cache |
|---|---|---|---|
| GET | `/api/health` | État du service (`status`, `version`, `contract_version`, `engine`) | `no-store` |
| POST | `/api/analyze` | Analyse un SMS (`message`) → score/label/risk_level/reasons/signals/engine | `no-store` |
| POST | `/api/reports` | Reçoit un signalement anonymisé (`message_hash`, `score`, `reason?`, `timestamp?`) | `no-store` |
| GET | `/api/conseils` | Liste versionnée de conseils de prévention | `public, max-age=3600` |

Notes :
- Moteur actuel : `tfidf+nnb` en mode `auto` si `models/spam_model.joblib` est présent,
  sinon `heuristique` (indicatif, explicable, repli automatique). Voir le
  [rapport d'évaluation B](../docs/RAPPORT_MODELE_B.md).
- Signalements : stockés en mémoire (`InMemoryReportStorage`) via `app.extensions["report_storage"]`. C branchera Firestore derrière la même interface.
- Aucun message brut n'est stocké ni journalisé. Les erreurs sont JSON (`error`, `code`, `details`).

## Structure

```text
backend/
├── app.py                  # Point d'entrée (dev / WSGI)
├── requirements.txt        # Dépendances runtime
├── requirements-dev.txt    # Dépendances test/dev
├── .env.example            # Variables d'environnement (sans secrets)
├── antiarnaque/
│   ├── __init__.py         # Factory Flask create_app()
│   ├── api.py              # Routes REST / validation / erreurs
│   ├── analyzer.py         # Analyse heuristique (remplaçable par ML)
│   ├── config.py           # Chargement config/env
│   ├── conseils.py         # Conseils de prévention (statique, versionné)
│   └── storage.py          # Report / ReportStorage / InMemoryReportStorage
└── tests/
    ├── test_health.py
    ├── test_errors.py
    ├── test_analyze.py
    ├── test_analyzer.py
    ├── test_reports.py
    └── test_conseils.py
```

## Lancer en local

```bash
cd backend
python -m venv .venv
# Windows : .\.venv\Scripts\Activate.ps1
# Linux/macOS : source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # puis adapter si besoin
python app.py
```

Le serveur écoute par défaut sur `http://0.0.0.0:5000`.

Depuis l'émulateur Android : `http://10.0.2.2:5000`. Depuis un téléphone réel : `http://<IP-LAN-du-PC>:5000` (même Wi‑Fi, pare-feu ouvert, HTTP clair autorisé uniquement pour localhost/10.0.2.2 côté app).

## Tests

```bash
cd backend
pytest -q
```

## Entraînement du modèle (programmeur B)

```bash
cd backend
python train_model.py        # télécharge UCI (CC BY 4.0), entraîne, exporte models/spam_model.joblib + metrics.json
```

Le script télécharge le corpus dans `backend/data/` (ignoré par Git) et vérifie
son empreinte SHA-256. Les exemples français synthétiques sont dans
`synthetic_examples.json`. Rapport complet : [`../docs/RAPPORT_MODELE_B.md`](../docs/RAPPORT_MODELE_B.md).

## Configuration (`.env`)

Voir [`.env.example`](.env.example). Variables principales :

- `HOST`, `PORT`, `FLASK_DEBUG`
- `MAX_MESSAGE_LENGTH` (défaut 5000), `MAX_CONTENT_LENGTH` (défaut 32768)
- `ANALYSIS_ENGINE` (`auto` | `heuristic` | `ml`)
- `MODEL_PATH`, `FIREBASE_CREDENTIALS_PATH`, `FIREBASE_PROJECT_ID`, `FIRESTORE_COLLECTION`

Ne jamais committer `.env` ni de clé Firebase.

## Règles

- Pas de secrets, pas de `.env`, pas de clés Firebase dans Git.
- Une branche par fonctionnalité, commits explicites, PR relue.
- Ne pas présenter un résultat HAM comme garantie de sécurité.
- Ne pas stocker de PIN, mot de passe, OTP ou message brut.