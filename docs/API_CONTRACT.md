# Contrat d'API — AntiArnaque (v1.0)

**Statut** : gelé — validé par les programmeurs A, B et C.  
**Date** : 05/12/2026  
**Périmètre** : API REST du backend Flask consommée par l'application Android.  
**Références** : `Cahier_des_charges_AntiArnaque.pdf` (§9, §10, §12, §13) et le client Android existant (`RemoteSmsAnalyzer`, `HttpReportService`).

---

## 1. Décisions de gel

| Sujet | Décision |
| --- | --- |
| Routes canoniques | `GET /api/health`, `POST /api/analyze`, `POST /api/reports`, `GET /api/conseils` |
| Compatibilité Android | **Priorité absolue** : les routes et champs déjà consommés par l'app sont conservés (`/api/analyze`, `/api/reports`) |
| Alias CDC | Aucun alias `/api/analyser` ou `/api/signalements` en v1 ; la correspondance est documentée en annexe |
| Format des scores | API en probabilité **`0.0–1.0` strict** pour `analyze` et `reports` ; l'app convertit en pourcentage pour l'affichage (CDC : 0–100) |
| Stockage des signalements | Non imposé par ce contrat : Firestore (C) ou autre, tant que la réponse respecte le format |
| Authentification | Aucune en v1 (comme le client actuel) ; à ajouter avant exposition publique |
| Versionnement | Pas de préfixe `/v1` en v1 pour ne pas casser l'app ; toute rupture future passera par `/api/v2` |

> Le CDC autorise explicitement de figer les noms de champs et codes d'erreur dans la documentation avant l'intégration Android (§9.2). Le présent document constitue ce gel.

---

## 2. Conventions générales

- **Base URL** : configurable dans l'app (émulateur : `http://10.0.2.2:5000`, téléphone : IP LAN du poste).
- **Encodage** : UTF-8.
- **Requêtes** : JSON, en-tête `Content-Type: application/json` (le `charset=utf-8` est accepté).
- **Réponses** : JSON, en-tête `Content-Type: application/json; charset=utf-8`.
- **Taille maximale du corps** : 32 Kio. Au-delà : `413 payload_too_large`.
- **Score** : nombre décimal entre `0.0` et `1.0` (4 décimales recommandées).
- **Date/heure** : entiers Unix en **millisecondes** pour les champs client (`timestamp`).
- **Champs inconnus** : ignorés (non stockés), sauf contenu brut interdit dans les signalements (voir §6).
- **En-têtes de cache** :
  - `/api/analyze` et `/api/reports` : `Cache-Control: no-store`.
  - `/api/conseils` : `Cache-Control: public, max-age=3600`.
  - `/api/health` : `Cache-Control: no-store`.
- **CORS** : non nécessaire pour Android. Si un client web est ajouté, autoriser explicitement les origines connues (jamais `*` en production avec credentials).

---

## 3. Format d'erreur

Toute erreur renvoie un JSON avec un code HTTP approprié :

```json
{
  "error": "Le champ 'message' est obligatoire et ne doit pas être vide.",
  "code": "invalid_message",
  "details": null
}
```

- `error` : message lisible (français), destiné au développeur ; l'app peut l'ignorer.
- `code` : identifiant stable et machine-readable (voir tableau).
- `details` : optionnel (objet ou chaîne), jamais de contenu sensible.

### Codes d'erreur

| HTTP | `code` | Cas |
| --- | --- | --- |
| 400 | `invalid_json` | Corps absent, JSON mal formé ou non-objet |
| 400 | `invalid_message` | `message` absent, non-string ou vide après `trim()` |
| 400 | `message_too_long` | `message` > 5000 caractères |
| 400 | `invalid_hash` | `message_hash` absent ou différent de 64 caractères hexadécimaux |
| 400 | `invalid_score` | `score` absent, non numérique ou hors `0.0–1.0` |
| 400 | `invalid_reason` | `reason` non-string ou > 300 caractères |
| 400 | `invalid_timestamp` | `timestamp` non entier ou négatif |
| 400 | `raw_message_forbidden` | Champ `message`/`texte` présent dans un signalement |
| 404 | `not_found` | Route inconnue |
| 405 | `method_not_allowed` | Méthode HTTP non autorisée |
| 413 | `payload_too_large` | Corps > 32 Kio |
| 415 | `unsupported_media_type` | `Content-Type` différent de `application/json` |
| 429 | `rate_limited` | Limitation de débit (production, seuils à définir) |
| 500 | `internal_error` | Erreur non prévue ; aucun détail technique exposé |
| 503 | `engine_unavailable` | Modèle/analyseur indisponible |
| 503 | `storage_unavailable` | Stockage des signalements indisponible |

> Une réponse `2xx` ne contient jamais le champ `error`.

---

## 4. `GET /api/health`

Vérifie que l'API répond. Utilisé par le CDC (EF-10) et les outils de supervision ; non appelé par l'app Android actuelle.

**Réponse `200` :**

```json
{
  "status": "ok",
  "version": "0.1.0",
  "contract_version": "1.0",
  "engine": "tfidf-multinomialnb"
}
```

| Champ | Type | Obligatoire | Description |
| --- | --- | --- | --- |
| `status` | string | oui | `ok` ou `degraded` |
| `version` | string | oui | Version du backend |
| `contract_version` | string | oui | Version du présent contrat (`1.0`) |
| `engine` | string \| null | non | Moteur d'analyse actif (transparence) |

`status = degraded` est autorisé si l'analyse peut encore répondre (ex. repli heuristique), ou si une dépendance non critique est absente. Ne pas renvoyer de secret ni de configuration interne.

---

## 5. `POST /api/analyze`

Analyse un SMS et renvoie la classe, le score, le niveau de risque et les explications.

### Requête

```json
{
  "message": "Félicitations, vous avez gagné 500 000 FCFA. Envoyez le code de validation."
}
```

| Champ | Type | Obligatoire | Règles |
| --- | --- | --- | --- |
| `message` | string | oui | `trim()` non vide, ≤ 5000 caractères |

**Règles serveur :**
- Le message est traité **en mémoire uniquement** : jamais persisté, jamais journalisé en clair.
- Le serveur ne doit pas renvoyer le message brut dans la réponse.
- Le client Android vérifie déjà une longueur minimale de 5 caractères ; le serveur n'impose que « non vide ».

### Réponse `200`

```json
{
  "score": 0.93,
  "label": "spam",
  "risk_level": "ELEVE",
  "reasons": [
    "Promesse de gain ou de récompense inhabituelle",
    "Demande de code confidentiel / OTP"
  ],
  "signals": ["gagn", "code de validation"],
  "engine": "tfidf-multinomialnb"
}
```

| Champ | Type | Obligatoire | Règles |
| --- | --- | --- | --- |
| `score` | number | oui | `0.0 ≤ score ≤ 1.0` |
| `label` | string | oui | `spam` ou `legit` (classe prédite par le modèle) |
| `risk_level` | string | oui | `FAIBLE`, `MOYEN` ou `ELEVE` |
| `reasons` | string[] | oui | 1 à 10 explications lisibles, chacune ≤ 300 caractères |
| `signals` | string[] | oui | 0 à 10 indices (mots-clés/features) ; peut être vide |
| `engine` | string | oui | Nom du moteur, ≤ 64 caractères (ex. `tfidf-multinomialnb`, `heuristique`) |

**Seuils de `risk_level` (identiques à `RiskLevel.fromScore()` côté Android) :**

| Score | `risk_level` |
| --- | --- |
| `< 0.40` | `FAIBLE` |
| `0.40 – 0.7499…` | `MOYEN` |
| `≥ 0.75` | `ELEVE` |

**Sémantique :**
- `label` reflète la classe du modèle ; `risk_level` reflète le score. Ils peuvent différer (ex. score 0.60 → `label = spam`, `risk_level = MOYEN`), mais ne doivent jamais être présentés comme une certitude.
- Les `reasons` sont affichées telles quelles dans l'application, sans réécriture.
- Un message `legit`/`FAIBLE` n'est **pas** une garantie de sécurité.

### Exemples d'erreurs

```json
{"error": "Le champ 'message' est obligatoire et ne doit pas être vide.", "code": "invalid_message"}
```

```json
{"error": "Le message dépasse la longueur maximale de 5000 caractères.", "code": "message_too_long"}
```

### Comportement client attendu

Le client actuel (`RemoteSmsAnalyzer`) :
- envoie `{"message": "..."}` avec un timeout de 6 s (connexion) / 10 s (lecture) ;
- accepte un `score` en pourcentage (`0–100`) et le convertit, mais **le backend v1 renvoie toujours `0–1`** ;
- si `risk_level` est absent ou inconnu, recalcule le niveau à partir du score ;
- si `reasons` est vide, affiche un texte générique ;
- bascule sur l'heuristique locale en cas d'erreur réseau/HTTP/JSON.

---

## 6. `POST /api/reports`

Reçoit un signalement **volontaire et anonymisé**. Le message brut n'est **jamais** transmis ni stocké.

### Requête

```json
{
  "message_hash": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "score": 0.93,
  "reason": "Promesse de gain inhabituelle",
  "timestamp": 1763920000000
}
```

| Champ | Type | Obligatoire | Règles |
| --- | --- | --- | --- |
| `message_hash` | string | oui | Empreinte SHA-256 hexadécimale de 64 caractères ; majuscules acceptées puis normalisées en minuscules |
| `score` | number | oui | `0.0–1.0` strict (probabilité) ; toute valeur hors de cet intervalle est rejetée |
| `reason` | string | non | ≤ 300 caractères ; `""` par défaut |
| `timestamp` | integer | non | Millisecondes Unix ≥ 0 ; défaut = heure serveur |

> Le backend normalise et stocke toujours une probabilité `0.0–1.0`. Le pourcentage `0–100` n'existe que côté affichage Android et dans le CDC.

**Règles serveur :**
- Champs `message`, `texte`, `text` ou `content` : **interdits**. Si présents → `400 raw_message_forbidden`, sans journaliser leur valeur.
- Le serveur ne stocke ni le message, ni le numéro de téléphone, ni l'adresse IP dans le document de signalement (les logs techniques doivent être expurgés).
- Les doublons (même `message_hash`) sont acceptés : plusieurs utilisateurs peuvent signaler le même contenu.
- L'empreinte SHA-256 seule n'est pas une anonymisation parfaite ; une évolution HMAC/sel est recommandée en production (voir `docs/INTEGRATION_FIREBASE.md`).

### Réponse `201`

```json
{
  "ok": true,
  "id": "report_01J8Z3K4M5N6P7Q8R9S0T1"
}
```

| Champ | Type | Obligatoire | Description |
| --- | --- | --- | --- |
| `ok` | boolean | oui | Toujours `true` si `201` |
| `id` | string | oui | Identifiant technique du signalement (format libre : Firestore doc ID, UUID, etc.) |

> Le client Android actuel ignore le corps de la réponse et considère tout code `2xx` comme un succès.

### Exemples d'erreurs

```json
{"error": "Le champ 'score' doit être un nombre entre 0.0 et 1.0.", "code": "invalid_score"}
```

```json
{"error": "Le champ 'message_hash' doit être une empreinte SHA-256 hexadécimale de 64 caractères.", "code": "invalid_hash"}
```

### Comportement client attendu

`HttpReportService` :
- envoie `message_hash`, `score`, `reason`, `timestamp` ;
- timeout 6 s / 10 s ;
- considère `2xx` comme envoyé, sinon laisse le signalement dans la file SQLite locale et réessaie lors d'une synchronisation manuelle.

---

## 7. `GET /api/conseils`

Renvoie les conseils de prévention (CDC EF-09). Endpoint public, statique et cacheable. Non utilisé par l'app Android actuelle (l'onglet Conseils est local), mais prévu par le CDC.

### Réponse `200`

```json
{
  "version": "1.0",
  "conseils": [
    {
      "id": "code-confidentiel",
      "titre": "Ne partagez jamais un code reçu par SMS",
      "texte": "Aucun service légitime ne vous demandera un code de validation, un PIN ou un mot de passe par SMS.",
      "categorie": "code"
    },
    {
      "id": "lien-suspect",
      "titre": "Vérifiez les liens avant de cliquer",
      "texte": "Méfiez-vous des liens raccourcis et des adresses qui imitent un service connu.",
      "categorie": "lien"
    }
  ]
}
```

| Champ | Type | Obligatoire | Description |
| --- | --- | --- | --- |
| `version` | string | oui | Version du contenu des conseils |
| `conseils` | object[] | oui | 1 à 20 conseils |
| `conseils[].id` | string | oui | Identifiant stable (slug) |
| `conseils[].titre` | string | oui | Titre court |
| `conseils[].texte` | string | oui | Conseil lisible |
| `conseils[].categorie` | string | non | Ex. `code`, `lien`, `paiement`, `urgence` |

Contenu initial recommandé : 7 conseils couvrant OTP/PIN, liens, Mobile Money, urgence, usurpation d'identité, données personnelles et vérification auprès d'un proche.

---

## 8. Sécurité et confidentialité

- **HTTPS obligatoire** en production/démonstration distante ; HTTP clair uniquement en local (`localhost`, `127.0.0.1`, `10.0.2.2`) comme le limite l'app.
- **Aucune authentification** en v1 : l'API d'analyse et de signalement est ouverte. Avant toute exposition publique : API key/token, limitation de débit et supervision.
- **Aucun message brut** persisté ou journalisé. L'analyse est éphémère.
- **Aucune donnée personnelle inutile** : pas de numéro, pas d'identité, pas de contacts.
- **Validation stricte** des entrées et taille maximale (32 Kio / 5000 caractères).
- **Erreurs contrôlées** : pas de stack trace, pas de secret, pas de configuration interne dans les réponses.
- **Firestore** (si utilisé) : accès en écriture contrôlé, lecture interdite aux clients ; credentials hors dépôt Git.
- **Modération** (CDC EF-11) : hors périmètre v1 ; si ajoutée, endpoints séparés avec authentification et autorisation.

---

## 9. Tests d'acceptation API (programmeur A)

| ID | Cas | Attendu |
| --- | --- | --- |
| A-T01 | `GET /api/health` | `200`, `status`, `version`, `contract_version` |
| A-T02 | Analyse message vide / espaces | `400 invalid_message` |
| A-T03 | Analyse message valide SPAM | `200`, `score` ∈ [0,1], `label` ∈ {spam,legit}, `risk_level` ∈ {FAIBLE,MOYEN,ELEVE}, `reasons` non vide |
| A-T04 | Analyse message de 5000 caractères | `200` |
| A-T05 | Analyse message de 5001 caractères | `400 message_too_long` |
| A-T06 | JSON mal formé / corps absent | `400 invalid_json` |
| A-T07 | `Content-Type` non JSON | `415 unsupported_media_type` |
| A-T08 | Corps > 32 Kio | `413 payload_too_large` |
| A-T09 | Signalement valide | `201`, `ok=true`, `id` string |
| A-T10 | Hash invalide (longueur/caractères) | `400 invalid_hash` |
| A-T11 | Score `0.0`, `0.5`, `1.0` | `201` |
| A-T12 | Score `-0.1`, `93`, `101`, `"0.9"`, booléen | `400 invalid_score` |
| A-T13 | `timestamp` négatif / string / booléen | `400 invalid_timestamp` |
| A-T14 | `reason` > 300 caractères | `400 invalid_reason` |
| A-T15 | Signalement contenant `message` brut | `400 raw_message_forbidden` |
| A-T16 | Route inconnue | `404 not_found` JSON |
| A-T17 | Méthode incorrecte | `405 method_not_allowed` JSON |
| A-T18 | `GET /api/conseils` | `200`, liste non vide, champs requis |
| A-T19 | Vérifier `Cache-Control` | `no-store` sur analyze/reports |
| A-T20 | Deux signalements identiques | `201` deux fois (doublons acceptés) |

---

## 10. Hors périmètre v1 / évolutions

- Authentification, comptes, rôles et modération (EF-11).
- Endpoint de statistiques publiques (`/api/reports/stats`) : non gelé ; s'il est ajouté, il devra être protégé.
- Limitation de débit : recommandée en production, seuils à définir après mesure (ne pas inventer de valeurs).
- Versionnement `/api/v2` et dépréciation formelle.
- Signalements directs Firestore depuis Android : le contrat privilégie l'API Flask ; une bascule Firestore doit conserver le même format de données.

---

## 11. Annexe — correspondance avec le cahier des charges

| CDC | Contrat v1 | Remarque |
| --- | --- | --- |
| `GET /api/health` | `GET /api/health` | Identique |
| `POST /api/analyser` | `POST /api/analyze` | Nom conservé pour l'app Android existante |
| `POST /api/signalements` | `POST /api/reports` | Nom conservé pour l'app Android existante |
| `GET /api/conseils` | `GET /api/conseils` | Identique |
| `classification: "SPAM" / "HAM"` | `label: "spam" / "legit"` | Minuscules |
| `score_risque: 96.4` (0–100) | `score: 0.964` (0–1) | L'app affiche `score × 100` |
| `explication: [...]` | `reasons: [...]` (+ `signals`) | Explications lisibles + indices |
| `success: true` | HTTP `200`/`201` | Le succès est porté par le code HTTP |

---

## 12. Changelog

| Version | Date | Modification |
| --- | --- | --- |
| 1.0 | 05/12/2026 | Gel validé : routes, schémas, erreurs, limites, compatibilité Android, endpoints health/conseils ; scores API strictement `0.0–1.0` |
