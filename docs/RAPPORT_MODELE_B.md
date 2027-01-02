# Rapport d'évaluation du modèle — Programmeur B (IA / classification SMS)

Modèle livré : **`tfidf+nnb`** (`TfidfVectorizer` + `MultinomialNB`), intégré dans
`backend/antiarnaque/analyzer.py` et sérialisé dans
`backend/models/spam_model.joblib`. Données chiffrées reproductibles :
`backend/models/metrics.json`.

---

## 1. Dataset et provenance

| Source | Volume | Licence | Traitement |
| --- | --- | --- | --- |
| UCI ML Repository — *SMS Spam Collection v.1* (Almeida et al., 2011), [dataset 228](https://archive.ics.uci.edu/dataset/228/sms+spam+collection) | 5 574 SMS (747 spam, 4 827 ham) | **CC BY 4.0** | Téléchargé à l'exécution de `train_model.py` dans `backend/data/` (ignoré par Git) ; empreinte SHA-256 vérifiée (`1587ea43…63ce3`) |
| `backend/synthetic_examples.json` | 75 SMS français fictifs (35 spam, 40 ham) | **CC0 1.0** (rédigés pour le projet) | Versionnés ; aucun numéro, nom, adresse ni URL réel |

Prévalence globale du spam : **13,84 %** (déséquilibre de classes important).
Aucun SMS réel ni aucune donnée personnelle n'est commité dans le dépôt. Les
exemples synthétiques couvrent les motifs francophones absents du corpus anglais :
FCFA, Mobile Money, OTP/code confidentiel, compte bloqué, urgence, liens raccourcis.

---

## 2. Prétraitement reproductible

Implémenté dans `antiarnaque.analyzer.preprocess()` et **partagé** avec
`backend/train_model.py` (aucune divergence entraînement / inférence) :

1. Normalisation Unicode `NFKC`, passage en minuscules, suppression des
   caractères de contrôle, fusion des espaces.
2. Remplacement des entités à risque par des jetons **conservés** (jamais supprimés) :
   - URL / raccourcisseurs → `__URL__`
   - montants avec devise (`FCFA`, `€`, `$`, `euros`…) → `__MONTANT__`
   - numéros de téléphone → `__NUMERO__`
   - codes numériques de 4 à 8 chiffres → `__CODE__`
3. Accents, ponctuation, mots d'urgence et montants restent exploitables par
   `TfidfVectorizer(sublinear_tf=True, ngram_range=(1, 2), min_df=2,
   max_features=10000, token_pattern=r"(?u)\b\w\w+\b")`.

---

## 3. Protocole de séparation et sélection des hyperparamètres

Aucune fuite de données : la séparation est effectuée **avant** tout
`fit_transform`, de façon stratifiée et reproductible (`random_state=42`) :

- **Test final** : 20 % (1 130 messages), jamais utilisé pour choisir un réglage.
- **Entraînement** : 80 % (4 519 messages), dont 20 % (904 messages) réservés à la
  **validation interne** pour choisir `alpha` et le seuil de décision.
- Réentraînement final sur les 4 519 messages avec les paramètres retenus.

Règle de sélection du seuil, **mesurée et non inventée** : maximisation de
`F_beta` avec `beta = 1,5` sur la validation interne (les faux négatifs SPAM→HAM
étant plus coûteux que les faux positifs, sans pour autant annuler le coût de ces
derniers). En cas d'égalité, le seuil le plus élevé est retenu.

| `alpha` | Seuil retenu (validation) | `F1,5` validation | FP validation | FN validation |
| --- | --- | --- | --- | --- |
| **0,1 (retenu)** | **0,2030** | **0,9303** | **8** | **9** |
| 0,3 | 0,0797 | 0,9213 | 17 | 7 |
| 0,5 | 0,1288 | 0,9120 | 11 | 11 |
| 1,0 | 0,1112 | 0,9004 | 11 | 13 |

Déséquilibre des classes : `MultinomialNB(fit_prior=True, alpha=0.1)` conserve la
fréquence de base réelle (prior spam ≈ 0,138) ; la décision est ajustée via le
seuil calibré, conformément à `docs/MODELE_IA.md`.

---

## 4. Résultats sur le jeu de test (1 130 messages, seuil 0,2030)

| Métrique (classe `spam`) | Valeur |
| --- | --- |
| Accuracy | **0,9867** |
| Précision | **0,9490** |
| Rappel | **0,9551** |
| F1 | **0,9521** |
| Taux de faux positifs (FPR) | **0,0082** (8 / 974 SMS légitimes) |
| Taux de faux négatifs (FNR) | **0,0449** (7 / 156 SMS spam) |

### Matrice de confusion

| Réel \ Prédit | `ham` (legit) | `spam` |
| --- | --- | --- |
| **`ham` (legit)** | TN = **966** | FP = **8** |
| **`spam`** | FN = **7** | TP = **149** |

### Comparaison au seuil par défaut 0,50 (mesurée sur le même test)

| Seuil | FP | FN | Précision | Rappel | F1 |
| --- | --- | --- | --- | --- | --- |
| 0,50 | 0 | 12 | 1,0000 | 0,9231 | 0,9600 |
| **0,2030 (retenu)** | 8 | 7 | 0,9490 | 0,9551 | 0,9521 |

Le seuil calibré réduit les faux négatifs de 12 à 7 au prix de 8 faux positifs,
choix cohérent avec l'objectif de ne pas laisser passer une arnaque, tout en
gardant un FPR < 1 %.

### Résultats par source

| Sous-ensemble | n | Accuracy | Précision | Rappel | FP | FN |
| --- | --- | --- | --- | --- | --- | --- |
| UCI (anglais) | 1 113 | 0,9883 | 0,9586 | 0,9521 | 6 | 7 |
| Synthétique français | 17 | 0,8824 | 0,8333 | 1,0000 | 2 | 0 |

---

## 5. Analyse spécifique des faux négatifs SPAM→HAM

7 messages spam du jeu de test ont été classés `legit` (probabilités estimées
entre 0,0023 et 0,1190). Faits marquants (sans recopier le contenu des SMS) :

- **6 sur 7** proviennent du corpus anglais UCI et utilisent un registre
  conversationnel ou affectif (« chat », « darling », « babe », « call me »)
  très proche de messages personnels légitimes : le modèle ne dispose pas de
  contexte sur l'expéditeur ni sur la relation avec l'utilisateur.
- Le 7e cas concerne une annonce de vente d'objet (« sale », « good condition »)
  étiquetée spam dans UCI mais ambiguë sans contexte.
- Aucun faux négatif parmi les exemples français synthétiques (rappel 1,00 sur ce
  sous-ensemble), mais l'échantillon est trop réduit (10 spam) pour conclure.

**Faux positifs (8)** : 6 SMS UCI et 2 SMS français synthétiques contenant des
mots légitimes à forte connotation transactionnelle (« virement », « facture »,
« code de validation »). L'atténuation passe par l'enrichissement du corpus
français légitime, pas par un seuil arbitraire.

---

## 6. Inférence, explicabilité et repli

- `active_engine_name()` renvoie `tfidf+nnb` si `ANALYSIS_ENGINE=ml`, ou en mode
  `auto` lorsque `backend/models/spam_model.joblib` est présent et valide ;
  sinon `heuristique` (repli automatique si le modèle est absent ou corrompu).
- `score` = `(P(spam) - prior_spam) / (1 - prior_spam)`, borné à `[0, 1]` et
  arrondi à 4 décimales : il mesure l'excès de probabilité au-dessus de la
  fréquence de base du corpus (0,0 lorsqu'aucun indice probant n'est détecté).
  `label` suit le seuil calibré ; `risk_level` applique les seuils Android
  figés (`< 0,40` FAIBLE, `< 0,75` MOYEN, `≥ 0,75` ELEVE).
- `signals` : features TF-IDF dont l'odds ratio spam/ham est ≥ 2 (`log-odds ≥ ln 2`),
  pondérées par leur poids TF-IDF, limitées à 10, traduites en libellés lisibles
  (`lien ou adresse web`, `montant d'argent`, `code numérique`,
  `numéro de téléphone`) et filtrées des mots fonctionnels. `reasons` associe
  une phrase de synthèse aux règles transparentes correspondantes.
- Le message brut n'est ni journalisé ni renvoyé, ni stocké dans l'artefact.

---

## 7. Limites et pistes d'amélioration

1. Le corpus principal est **anglais** (2011) et ne reflète pas les arnaques
   francophones récentes (phishing Mobile Money, liens raccourcis, usurpation
   d'identité) : les 75 exemples français synthétiques ne suffisent pas à
   valider la généralisation en français. Collecter un corpus français réel
   annoté (avec accord éthique et anonymisation) est la priorité.
2. Le score est **indicatif**, non calibré en probabilité de fraude : un
   résultat `legit`/`FAIBLE` n'est jamais une garantie de sécurité (contrat v1).
3. Le modèle est sensible au vocabulaire exact : une reformulation ou une faute
   de frappe peut faire basculer la prédiction. Une extension avec
   caractères n-grammes ou un modèle pré-entraîné multilingue est à étudier.
4. Le seuil 0,2030 est calibré pour le couple dataset/prior actuel ; le
   recalculer à chaque nouveau jeu d'entraînement via `train_model.py`.

---

## 8. Reproduction

```bash
cd backend
python train_model.py                 # télécharge UCI (si absent), entraîne, exporte joblib + metrics.json
python -m pytest -q                   # 81 tests : 63 A + 18 B (prétraitement / entraînement / inférence / API)
```

Fichiers livrés par B : `backend/train_model.py`, `backend/synthetic_examples.json`,
`backend/models/spam_model.joblib`, `backend/models/metrics.json`,
`backend/antiarnaque/analyzer.py`, `backend/tests/test_preprocessing.py`,
`backend/tests/test_training.py`, `backend/tests/test_ml.py`,
`docs/RAPPORT_MODELE_B.md`. `backend/antiarnaque/api.py`, `config.py`,
`__init__.py` et `storage.py` n'ont pas été modifiés (contrat v1.0 gelé).
