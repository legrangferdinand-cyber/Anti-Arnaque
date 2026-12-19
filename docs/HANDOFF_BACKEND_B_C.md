# Passation backend — B (modèle ML) et C (Firestore)

État au 19/12/2026 : A0 → A5 sont livrés, mergés dans `develop` et `main`
(`3b9d5fa`), poussés sur `origin`. Les 63 tests passent :

```bash
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

**Règle commune : le contrat [`API_CONTRACT.md`](API_CONTRACT.md) est gelé en v1.0.**
Aucune route, aucun champ de requête/réponse, aucun code d'erreur ne doit changer
sans accord des trois programmeurs et mise à jour de l'app Android.

---

## Handoff B — TF-IDF + MultinomialNB

### Périmètre

Uniquement `backend/antiarnaque/analyzer.py` (et les tests associés). Les routes
`api.py` ne doivent **pas** être modifiées : elles appellent déjà les trois
fonctions publiques ci-dessous.

### Interface à conserver

```python
risk_level_for_score(score: float) -> str          # FAIBLE / MOYEN / ELEVE
active_engine_name(configured_engine: str) -> str  # <= 64 caractères
analyze_message(message: str) -> dict              # réponse /api/analyze
```

`analyze_message()` doit continuer à renvoyer **exactement** ces clés :

| Clé | Type | Contrainte |
|---|---|---|
| `score` | float | `0.0 <= score <= 1.0` (jamais un pourcentage 0–100) |
| `label` | str | `"spam"` ou `"legit"` |
| `risk_level` | str | `"FAIBLE"`, `"MOYEN"` ou `"ELEVE"` (seuils 0.40 / 0.75) |
| `reasons` | list[str] | <= 10 éléments, <= 300 caractères chacun |
| `signals` | list[str] | <= 10 éléments, explicables par l'utilisateur |
| `engine` | str | <= 64 caractères (`"tfidf+nnb"` par exemple) |

### À faire

1. Entraîner `TfidfVectorizer` + `MultinomialNB` (dataset public type
   `UCI SMS Spam Collection` + exemples locaux), sérialiser dans
   `backend/models/spam_model.joblib`.
2. `MODEL_PATH` est déjà défini dans `config.py` (`models/spam_model.joblib`) ;
   l'utiliser sans nouvelle variable.
3. Brancher `ANALYSIS_ENGINE` (`auto` | `heuristic` | `ml`) :
   - `ml` → modèle ;
   - `heuristic` → heuristique actuelle ;
   - `auto` → modèle si présent, sinon repli heuristique.
4. Faire remonter le nom réel du moteur par `active_engine_name()` pour que
   `GET /api/health` et le champ `engine` de `/api/analyze` restent cohérents.
5. Produire des `signals` lisibles à partir des features TF-IDF les plus fortes
   (poids positifs) — c'est une exigence pédagogique, pas une boîte noire.
6. **Ne jamais journaliser le message brut**, ni dans les logs, ni dans les
   exceptions. `api.py` gère déjà la validation et le `no-store`.

### Non-régression

- `tests/test_analyzer.py`, `tests/test_analyze.py` et `tests/test_health.py`
  doivent rester verts tels quels.
- Ajouter des tests pour le chargement du modèle, le repli si fichier absent,
  et la borne `score ∈ [0,1]`.
- Documenter accuracy, precision, recall, F1, matrice de confusion, et mesurer
  séparément les faux positifs (SMS légitime classé arnaque). Voir
  [`MODELE_IA.md`](MODELE_IA.md).

---

## Handoff C — Firestore

### Périmètre

`backend/antiarnaque/storage.py` et l'enregistrement de l'extension dans
`backend/antiarnaque/__init__.py`. `api.py` ne change pas : il appelle déjà

```python
current_app.extensions["report_storage"].save(report)
```

### Interface à conserver

```python
class ReportStorage:
    def save(self, report: Report) -> str: ...

@dataclass(frozen=True)
class Report:
    message_hash: str   # SHA-256 hexadécimal, 64 caractères
    score: float        # 0.0–1.0
    reason: str         # <= 300 caractères
    timestamp: int      # millisecondes Unix
```

`save()` renvoie une **chaîne** (ID de document Firestore ou UUID) : la réponse
`POST /api/reports` est `{"ok": true, "id": "<string>"}` avec le statut **201**.
Les doublons de `message_hash` restent acceptés (plusieurs personnes peuvent
signaler le même message).

### À faire

1. Ajouter `FirestoreReportStorage(ReportStorage)` utilisant
   `firebase-admin` (à ajouter à `backend/requirements.txt`).
2. Utiliser les variables déjà prévues dans `config.py` :
   `FIREBASE_CREDENTIALS_PATH`, `FIREBASE_PROJECT_ID`, `FIRESTORE_COLLECTION`.
3. Dans `create_app()`, choisir l'implémentation selon la configuration :
   Firestore si credentials présents, sinon `InMemoryReportStorage` (repli
   développement/tests).
4. Stocker uniquement les quatre champs de `Report` — **aucun message brut**.
   Les credentials restent hors Git (`.env` ignoré).
5. Règles Firestore : lecture interdite au client, création seulement avec
   `message_hash` de 64 caractères et `score` numérique dans `[0,1]`. Voir
   [`INTEGRATION_FIREBASE.md`](INTEGRATION_FIREBASE.md) pour les règles et le
   miroir Android.

### Non-régression

- `tests/test_reports.py` doit rester vert sans credentials (repli mémoire).
- Ajouter un test d'intégration avec l'émulateur Firestore ou un mock du client.
- Vérifier les en-têtes `Cache-Control: no-store` et le format d'erreur plat
  (`error`, `code`, `details`).

---

## Validation finale attendue (A+B+C)

```bash
cd backend
.\.venv\Scripts\python.exe -m pytest -q
curl http://127.0.0.1:5000/api/health
curl -X POST http://127.0.0.1:5000/api/analyze \
  -H 'Content-Type: application/json' \
  -d '{"message":"Félicitations, vous avez gagné 50000 FCFA, cliquez ici"}'
curl -X POST http://127.0.0.1:5000/api/reports \
  -H 'Content-Type: application/json' \
  -d '{"message_hash":"<64 hex>","score":0.65,"reason":"gain · lien"}'
curl http://127.0.0.1:5000/api/conseils
```

Le client Android doit continuer à afficher le score, le niveau, les signaux,
le nom du moteur et « Signalé ✓ » sans modification de code.
