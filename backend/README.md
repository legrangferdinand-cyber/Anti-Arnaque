# Backend Anti-Arnaque (Flask)

API utilisée par l'application Android Anti-Arnaque. Elle respecte le contrat
[`docs/API_CONTRACT.md`](../docs/API_CONTRACT.md) :

| Méthode | Route | Rôle |
| --- | --- | --- |
| `GET` | `/health` | État du service et moteur actif |
| `POST` | `/api/analyze` | Score de risque, verdict, explications et signaux |
| `POST` | `/api/reports` | Réception d'un signalement **anonymisé** |
| `GET` | `/api/reports/stats` | Agrégats anonymes (total, doublons, score moyen) |

Le message brut **n'est jamais stocké ni journalisé**. Seule son empreinte
SHA-256 est enregistrée pour les signalements.

## Structure

```
backend/
├── app.py                  Point d'entrée (python app.py)
├── antiarnaque/
│   ├── __init__.py         Factory Flask, gestion d'erreurs JSON
│   ├── api.py              Routes HTTP
│   ├── analyzer.py         Heuristique explicable + modèle ML optionnel
│   ├── config.py           Configuration via variables d'environnement
│   └── storage.py          SQLite (signalements + statistiques)
├── tests/                  Tests pytest
├── requirements.txt        Dépendances d'exécution
├── requirements-dev.txt    Dépendances de test
└── requirements-ml.txt     Dépendances optionnelles scikit-learn
```

## Installation

Prérequis : Python 3.10 ou plus récent (testé avec 3.13).

### Windows (PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Si PowerShell bloque l'activation du venv :
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### Linux / macOS

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Le serveur écoute sur `0.0.0.0:5000` (accessible depuis l'émulateur Android via
`http://10.0.2.2:5000`). La base SQLite `data/reports.db` est créée au démarrage.

## Configuration

Copier `.env.example` en `.env` (facultatif, des valeurs par défaut existent) :

| Variable | Défaut | Description |
| --- | --- | --- |
| `HOST` | `0.0.0.0` | Interface d'écoute |
| `PORT` | `5000` | Port HTTP |
| `FLASK_DEBUG` | `0` | `1` active le rechargement automatique |
| `DATABASE_PATH` | `data/reports.db` | Base SQLite (relatif au dossier `backend/`) |
| `ANALYSIS_ENGINE` | `auto` | `auto`, `heuristic` ou `ml` |
| `MODEL_PATH` | vide (désactivé) | Modèle scikit-learn optionnel |
| `ENGINE_NAME` | vide | Nom du moteur renvoyé dans `engine` |
| `MAX_MESSAGE_LENGTH` | `5000` | Longueur maximale d'un message |

## Exemples d'appels

```bash
curl http://localhost:5000/health

curl -X POST http://localhost:5000/api/analyze \
  -H "Content-Type: application/json" \
  -d "{\"message\":\"Félicitations, vous avez gagné ! Envoyez le code de validation.\"}"

curl -X POST http://localhost:5000/api/reports \
  -H "Content-Type: application/json" \
  -d "{\"message_hash\":\"9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08\",\"score\":0.93,\"reason\":\"Promesse de gain inhabituelle\",\"timestamp\":1763920000000}"
```

Réponse de `/api/analyze` :

```json
{
  "score": 0.79,
  "label": "spam",
  "risk_level": "ELEVE",
  "reasons": ["Promesse de gain ou de récompense inhabituelle", "..."],
  "signals": ["gagn", "code de validation recu"],
  "engine": "heuristique-backend"
}
```

Un score en pourcentage (`0–100`) est accepté pour les signalements et converti
automatiquement, comme côté Android.

## Moteur d'analyse

- **Heuristique (défaut)** : portage des règles du client Android
  (`HeuristicSmsAnalyzer`), avec les mêmes seuils (`< 0,40` faible,
  `0,40–0,74` moyen, `≥ 0,75` élevé). Il renvoie des raisons lisibles et les
  mots-clés détectés, sans dépendance lourde.
- **Modèle ML (optionnel)** : entraîner un classifieur binaire scikit-learn
  exposant `predict_proba`, l'exporter avec `joblib`, puis installer
  `requirements-ml.txt` et définir `MODEL_PATH`. Avec `ANALYSIS_ENGINE=auto`,
  tout modèle absent ou illisible provoque un repli automatique sur
  l'heuristique (un avertissement est journalisé).

```powershell
pip install -r requirements-ml.txt
# Exemple d'export depuis un notebook :
# import joblib; joblib.dump(pipeline, "models/spam_model.joblib")
```

Le rapport d'évaluation (accuracy, précision, rappel, F1, matrice de confusion)
reste attendu de la branche ML — voir [`docs/MODELE_IA.md`](../docs/MODELE_IA.md).

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

Les tests utilisent une base SQLite temporaire et ne touchent pas `data/`.

## Déploiement

Serveur WSGI compatible Windows et Linux :

```bash
waitress-serve --host 0.0.0.0 --port 5000 app:app
```

Pour une exposition sur Internet :

- passer derrière HTTPS (reverse proxy Caddy/Nginx) ;
- ajouter une authentification ou une limitation de débit sur `/api/reports`
  (le contrat actuel n'en impose pas) ;
- restreindre `/api/reports/stats` aux administrateurs ;
- sauvegarder uniquement `data/reports.db` (données déjà anonymisées).

## Vie privée

- Aucun message brut n'est écrit sur disque ni dans les logs.
- L'analyse est éphémère : seule la réponse est renvoyée au client.
- Les signalements contiennent une empreinte SHA-256, un score, un motif et un
  horodatage — jamais de numéro de téléphone ni de contenu.
- Les réponses `/api/*` sont marquées `Cache-Control: no-store`.
