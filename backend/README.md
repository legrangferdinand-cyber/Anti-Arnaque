# Backend AntiArnaque — squelette (réinitialisé)

Ce dossier a été **réinitialisé sans implémentation** sur la branche `feature/initialisation_backend`, conformément au cahier des charges.  
Il contient uniquement la structure, les dépendances déclarées et la répartition des tâches.

## Références

- **Cahier des charges** : `Cahier_des_charges_AntiArnaque.pdf` (racine du dépôt)
- **Contrat API existant (frontend Android)** : `docs/API_CONTRACT.md`
- **Notes modèle IA** : `docs/MODELE_IA.md`

> **Point d'alignement important** : le CDC propose `POST /api/analyser`, `POST /api/signalements`, `GET /api/conseils` avec `classification`/`score_risque`/`explication`.  
> Le frontend Android actuel consomme `POST /api/analyze`, `POST /api/reports` avec `score`/`label`/`risk_level`/`reasons`/`signals`/`engine` (voir `docs/API_CONTRACT.md`).  
> **L'équipe doit figer un contrat unique avant l'implémentation** (adapter le backend au contrat existant, ou faire évoluer le frontend avec accord explicite).

## Structure cible

```text
backend/
├── app.py                  # Entrée serveur (WSGI/dev)
├── requirements.txt        # Dépendances runtime
├── requirements-dev.txt    # Dépendances test/dev
├── .env.example            # Variables d'environnement (sans secrets)
├── antiarnaque/
│   ├── __init__.py         # Factory Flask create_app()
│   ├── config.py           # Chargement config/env
│   ├── api.py              # Routes REST / validation / erreurs
│   ├── analyzer.py         # Chargement modèle + prédiction + explications
│   └── storage.py          # Signalements Firestore / persistance
├── tests/                  # Tests pytest
├── models/                 # Artefacts ML exportés (joblib) - non commités si lourds/sensibles
└── data/                   # Données runtime locales (ignorées)
```

## Répartition des tâches — 3 programmeurs backend

### Programmeur A — API Flask & intégration

**Objectif** : exposer une API REST stable, validée, documentée, consommable par l'app Android.

| Priorité | Tâche | Détail / critère d'acceptation |
|---|---|---|
| Haute | Initialiser la factory Flask | `create_app()` dans `antiarnaque/__init__.py`, configuration via `config.py`, point d'entrée `app.py`. |
| Haute | Configuration & environnement | Charger `.env` (`HOST`, `PORT`, `DEBUG`, limites, chemins modèle/Firebase). Aucune valeur secrète en dur. |
| Haute | Endpoint santé | `GET /api/health` retourne l'état du service (et état modèle si possible). |
| Haute | Endpoint analyse | `POST /api/analyser` ou `/api/analyze` (contrat figé) : valider JSON, champ `message`, texte non vide, taille max, appeler l'analyseur, retourner réponse conforme. |
| Haute | Gestion des erreurs | Réponses JSON propres pour 400/404/405/413/500 ; pas de stack trace exposée ; logs serveur utiles. |
| Moyenne | Endpoint conseils | `GET /api/conseils` : renvoyer une liste statique/versionnée de conseils de prévention (CDC EF-09). |
| Haute | Intégration Android | Tester avec l'émulateur Android (`10.0.2.2`), documenter l'URL, CORS/headers si nécessaire, format exact attendu par Retrofit/Gson. |
| Moyenne | Documentation API | Mettre à jour `docs/API_CONTRACT.md` ou fournir un contrat final; exemples curl/Postman. |
| Moyenne | Tests API | Tests pytest des routes (cas valide, message vide, JSON invalide, taille excessive, erreur analyseur). |

**Livrables** : `app.py`, `antiarnaque/__init__.py`, `antiarnaque/config.py`, `antiarnaque/api.py`, tests routes, doc contrat.

### Programmeur B — IA / classification SMS

**Objectif** : fournir un classifieur SPAM/HAM fiable, évalué, explicable et intégrable au backend.

| Priorité | Tâche | Détail / critère d'acceptation |
|---|---|---|
| Haute | Préparer le dataset | Dataset public SMS spam documenté (licence/provenance). Compléments synthétiques locaux clairement identifiés. Ne pas committer de données sensibles. |
| Haute | Prétraitement | Nettoyage texte sans supprimer les signaux utiles (URL, montants, mots de pression). Pipeline reproductible. |
| Haute | Entraînement modèle | Pipeline `TF-IDF + MultinomialNB` (CDC §8.2). Split train/test sans fuite. Sauvegarder le pipeline complet avec `joblib`. |
| Haute | Évaluation | Rapport avec accuracy, précision, rappel, F1, matrice de confusion. Analyse spécifique des faux négatifs (SPAM classé HAM). Pas de seuils inventés avant mesure. |
| Haute | Module d'inférence | `analyzer.py` : charger le modèle, prédire SPAM/HAM, produire un score indicatif (0-1 ou 0-100 selon contrat). Gérer modèle absent/illisible proprement. |
| Haute | Explicabilité | Combiner signaux transparents (PIN/OTP, gain, urgence, URL, Mobile Money, etc.) et sortie modèle. Ne jamais présenter une règle comme preuve certaine. |
| Moyenne | Calibration/qualité score | Vérifier le comportement du score/probabilité; calibrer si nécessaire; documenter la signification du score. |
| Moyenne | Versionnement modèle | Convention de nommage, métadonnées (date, dataset, métriques), script `train.py`/notebook reproductible. |
| Moyenne | Tests IA | Tests unitaires du prétraitement, du format de sortie, du chargement modèle; cas SPAM/HAM connus sur jeu de test contrôlé. |

**Livrables** : script/notebook d'entraînement, rapport de métriques, `models/` (ou artefact livré), `antiarnaque/analyzer.py`, tests.

### Programmeur C — Signalements, données & qualité

**Objectif** : gérer les signalements collectifs de façon sécurisée, confidentielle et robuste.

| Priorité | Tâche | Détail / critère d'acceptation |
|---|---|---|
| Haute | Modèle de signalement | Définir les champs retenus (CDC §10.2) : hash/texte masqué, motif, score, date, statut, identifiant technique optionnel. Minimiser les données personnelles. |
| Haute | Endpoint signalements | `POST /api/signalements` ou `/api/reports` : validation stricte, acceptation du hash SHA-256 si contrat existant, stockage réussi = réponse 2xx. |
| Haute | Intégration Firestore | Initialiser Firebase Admin SDK via credentials hors dépôt. Règles de sécurité Firestore documentées (pas d'accès non autorisé). |
| Moyenne | Mode dégradé | Stratégie si Firestore/réseau indisponible : file locale, retry, ou réponse explicite. À valider avec l'équipe. |
| Moyenne | Consultation/stats | Endpoint/modération interne ou `GET /api/reports/stats` si retenu; accès protégé si exposé. Pas de fuite de données. |
| Haute | Sécurité & confidentialité | Aucune clé privée dans Git, pas de PIN/mot de passe/OTP stocké, validation taille/format, journalisation sans message brut. |
| Haute | Tests stockage | Tests pytest avec Firestore mocké/émulé; cas hash invalide, score invalide, doublon, indisponibilité. |
| Moyenne | Déploiement | Procédure d'exécution locale, Waitress/Gunicorn selon cible, variables d'environnement, checklist HTTPS pour production/démo distante. |
| Moyenne | Qualité projet | `.gitignore`, structure propre, commandes de test, revue des dépendances, README de lancement. |

**Livrables** : `antiarnaque/storage.py`, intégration Firebase, tests signalements, doc déploiement/sécurité.

## Dépendances entre tâches

| Dépendance | Impact |
|---|---|
| Contrat API figé (A + équipe) | B et C doivent retourner/stocker des champs compatibles avec Android. |
| Format sortie analyseur (B) | A l'expose directement dans la route d'analyse. |
| Format signalement (C + Android) | Détermine validation API et stockage Firestore. |
| Credentials Firebase (C) | Nécessaires seulement pour l'intégration réelle; mocker en test. |
| Modèle `.joblib` (B) | A/C peuvent travailler avec un analyseur mock tant que le modèle n'est pas prêt. |

## Plan de démarrage recommandé

1. **Tous** : valider le contrat API final (noms de routes + champs JSON + codes erreur).
2. **A** : créer l'app Flask vide avec `/api/health` et validation JSON.
3. **B** : préparer dataset et script d'entraînement; fournir un premier modèle ou un mock.
4. **C** : définir le schéma Firestore/signalement et les règles de sécurité.
5. **A+B+C** : intégrer analyse + signalements, puis tests end-to-end avec l'app Android.

## Commandes (quand l'implémentation commencera)

```bash
cd backend
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env  # puis adapter
python app.py
pytest -q
```

## Règles d'équipe

- Pas de secrets, pas de `.env`, pas de clés Firebase dans Git.
- Une branche par fonctionnalité, commits explicites, PR relue.
- Ne pas présenter un résultat HAM comme garantie de sécurité.
- Ne pas stocker de PIN, mot de passe, OTP ou données personnelles inutiles.
