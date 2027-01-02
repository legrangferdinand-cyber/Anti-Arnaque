"""Classification des SMS : modèle TF-IDF + MultinomialNB et repli heuristique.

Le message est traité exclusivement en mémoire : il n'est ni stocké ni journalisé
en clair. Le prétraitement `preprocess()` est partagé avec `backend/train_model.py`
afin de garantir une inférence identique à l'entraînement.

Trois fonctions publiques sont utilisées par `api.py` (contrat v1.0 gelé) :
`risk_level_for_score`, `active_engine_name` et `analyze_message`.
"""

from __future__ import annotations

import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib

from .config import Config

HEURISTIC_ENGINE_NAME = "heuristique"
ML_ENGINE_NAME = "tfidf+nnb"

# Seuil de l'heuristique uniquement ; le modèle utilise le seuil calibré
# lors de l'évaluation (stocké dans l'artefact joblib).
SPAM_THRESHOLD = 0.45

# Motifs transparents : (regex, poids, explication, signal).
_RULES: tuple[tuple[re.Pattern[str], float, str, str], ...] = (
    (
        re.compile(r"\b(?:gagn\w*|gain|récompense|prix|jackpot|loterie)\b"),
        0.30,
        "Promesse de gain ou de récompense inhabituelle",
        "gain",
    ),
    (
        re.compile(r"\b(?:code|otp|pin|mot de passe|code confidentiel)\b"),
        0.35,
        "Demande de code confidentiel / OTP",
        "code confidentiel",
    ),
    (
        re.compile(
            r"\b(?:urgent|urgente|immédiatement|immediatement|vite|dernière chance|expire|expiration)\b"
        ),
        0.20,
        "Pressions temporelles ou urgence inhabituelle",
        "urgence",
    ),
    (
        re.compile(r"(?:https?://|www\.|bit\.ly|\blien\b|\bcliquez\b)"),
        0.15,
        "Lien ou invitation à cliquer non sollicitée",
        "lien",
    ),
    (
        re.compile(
            r"\b(?:compte bloqué|bloqué|suspendu|vérifiez votre compte|mise à jour)\b"
        ),
        0.25,
        "Prétexte de compte bloqué ou de vérification",
        "compte",
    ),
    (
        re.compile(r"(?:fcfa|mobile money|paiement|virement|€|\$)"),
        0.20,
        "Demande de paiement ou de transfert d'argent",
        "argent",
    ),
    (
        re.compile(r"\bfélicitations?\b"),
        0.15,
        "Formule de félicitations inhabituelle",
        "félicitations",
    ),
    (
        re.compile(r"\b(?:offre|gratuit|promotion|remise)\b"),
        0.10,
        "Offre ou promotion inhabituelle",
        "offre",
    ),
)

_NO_SIGNAL_REASON = "Aucun signal suspect détecté par l'analyse heuristique."
_NO_SIGNAL_ML_REASON = (
    "Aucun signal suspect détecté par le modèle. "
    "Un résultat « legit » n'est pas une garantie de sécurité."
)

# Nettoyage reproductible : les entités à risque sont remplacées par des
# jetons lisibles plutôt que supprimées, pour préserver les signaux utiles.
_URL_RE = re.compile(
    r"(?:https?://|www\.)\S+|(?:\b[a-z0-9-]+\.)?(?:bit\.ly|tinyurl\.com|t\.co|goo\.gl|ow\.ly)\S*",
    re.IGNORECASE,
)
_AMOUNT_RE = re.compile(
    r"\b\d[\d\s.,]*\s*(?:fcfa|euros?|eur|usd|cdf|xof|€|\$)",
    re.IGNORECASE,
)
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s.\-()]{7,}\d)")
_CODE_RE = re.compile(r"\b\d{4,8}\b")
_SPACES_RE = re.compile(r"\s+")

_PLACEHOLDER_LABELS = {
    "__URL__": "lien ou adresse web",
    "__MONTANT__": "montant d'argent",
    "__CODE__": "code numérique",
    "__NUMERO__": "numéro de téléphone",
}


def _readable_feature(token: str) -> str:
    """Traduit les jetons d'entités en libellés compréhensibles par l'utilisateur."""
    lowered = token.lower()
    for placeholder, label in _PLACEHOLDER_LABELS.items():
        if placeholder.lower() in lowered:
            return label
    return token

# Un feature n'est affiché comme « signal » que si sa probabilité est au moins
# deux fois supérieure sous la classe spam (odds ratio >= 2), afin d'éviter
# d'exposer du bruit statistique à l'utilisateur.
_MIN_SIGNAL_LOG_ODDS = math.log(2.0)

# Mots fonctionnels sans valeur explicative pour l'utilisateur (filtrage de
# l'affichage uniquement : le modèle entraîné n'est pas modifié).
_GENERIC_TOKENS = frozenset(
    {
        "a", "ai", "au", "aux", "avec", "ce", "ces", "cet", "cette", "contre",
        "dans", "de", "des", "du", "elle", "en", "et", "est", "il", "je", "la",
        "le", "les", "lui", "ma", "mes", "mon", "ne", "nos", "notre", "on",
        "ou", "par", "pas", "pour", "que", "qui", "sa", "se", "ses", "son",
        "sur", "ta", "te", "tes", "toi", "ton", "tu", "un", "une", "vos",
        "votre", "vous",
        "the", "and", "for", "you", "your", "of", "to", "in", "is", "on", "a",
        "this", "that", "with", "it", "me", "my", "be", "are", "at", "from",
    }
)


def preprocess(text: str) -> str:
    """Normalise un SMS sans effacer URL, montants, codes ou marqueurs d'urgence."""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = "".join(
        char if char.isprintable() or char in " \t\n\r" else " "
        for char in normalized
    )
    cleaned = normalized.lower()
    cleaned = _URL_RE.sub(" __URL__ ", cleaned)
    cleaned = _AMOUNT_RE.sub(" __MONTANT__ ", cleaned)
    cleaned = _PHONE_RE.sub(" __NUMERO__ ", cleaned)
    cleaned = _CODE_RE.sub(" __CODE__ ", cleaned)
    return _SPACES_RE.sub(" ", cleaned).strip()


def _config_value(name: str, default: str) -> str:
    """Lit la configuration Flask active, ou celle du module à défaut."""
    try:
        from flask import current_app, has_app_context

        if has_app_context() and name in current_app.config:
            return str(current_app.config[name])
    except ImportError:
        pass
    return str(getattr(Config, name, default))


@lru_cache(maxsize=8)
def _load_model(path: str) -> dict[str, Any] | None:
    """Charge et valide l'artefact joblib ; renvoie None si absent ou illisible."""
    if not path:
        return None
    model_file = Path(path).expanduser()
    if not model_file.is_file():
        return None
    try:
        bundle = joblib.load(model_file)
    except Exception:  # noqa: BLE001 - repli sans exposer le contenu du modèle
        return None

    if not isinstance(bundle, dict):
        return None
    vectorizer = bundle.get("vectorizer")
    classifier = bundle.get("classifier")
    spam_index = bundle.get("spam_index")
    threshold = bundle.get("threshold")
    if (
        vectorizer is None
        or classifier is None
        or not isinstance(spam_index, int)
        or isinstance(spam_index, bool)
        or spam_index not in (0, 1)
        or isinstance(threshold, bool)
        or not isinstance(threshold, (int, float))
        or not 0.0 <= float(threshold) <= 1.0
    ):
        return None
    if not hasattr(vectorizer, "transform") or not hasattr(
        vectorizer, "get_feature_names_out"
    ):
        return None
    if not hasattr(classifier, "predict_proba") or not hasattr(
        classifier, "feature_log_prob_"
    ):
        return None
    return bundle


def _select_engine(configured_engine: str, model_path: str) -> str:
    engine = configured_engine.strip().lower()
    if engine == "heuristic":
        return HEURISTIC_ENGINE_NAME
    if engine in {"ml", "auto"} and _load_model(model_path) is not None:
        return ML_ENGINE_NAME
    return HEURISTIC_ENGINE_NAME


def risk_level_for_score(score: float) -> str:
    """Applique les seuils identiques à `RiskLevel.fromScore()` (Android)."""
    if not 0.0 <= score <= 1.0:
        raise ValueError("Le score doit être compris entre 0.0 et 1.0.")
    if score < 0.40:
        return "FAIBLE"
    if score < 0.75:
        return "MOYEN"
    return "ELEVE"


def active_engine_name(
    configured_engine: str | None = None, *, model_path: str | None = None
) -> str:
    """Renvoie le moteur réellement utilisé (<= 64 caractères, contrat v1)."""
    engine = configured_engine or _config_value("ANALYSIS_ENGINE", "auto")
    path = model_path if model_path is not None else _config_value("MODEL_PATH", "")
    return _select_engine(str(engine), path)


# Moteur actif avec la configuration par défaut (utile aux diagnostics/tests).
ENGINE_NAME = active_engine_name()


def _top_signals(
    matrix: Any,
    classifier: Any,
    spam_index: int,
    vectorizer: Any,
    limit: int = 10,
) -> list[str]:
    """Extrait les features TF-IDF qui poussent le plus vers la classe spam."""
    ham_index = 1 - spam_index
    log_odds = (
        classifier.feature_log_prob_[spam_index]
        - classifier.feature_log_prob_[ham_index]
    )
    feature_names = vectorizer.get_feature_names_out()
    coo = matrix.tocoo()
    contributions: list[tuple[float, str]] = []
    for index, weight in zip(coo.col, coo.data):
        odds_log = float(log_odds[index])
        if odds_log < _MIN_SIGNAL_LOG_ODDS:
            continue
        token = str(feature_names[index])
        parts = token.split()
        has_placeholder = any(marker.lower() in token.lower() for marker in _PLACEHOLDER_LABELS)
        if not has_placeholder and (
            len(token) <= 2 or all(part in _GENERIC_TOKENS for part in parts)
        ):
            continue
        importance = float(weight) * odds_log
        if importance <= 0.0:
            continue
        contributions.append((importance, _readable_feature(token)))

    contributions.sort(key=lambda item: item[0], reverse=True)
    signals: list[str] = []
    for _, readable in contributions:
        if readable not in signals:
            signals.append(readable)
        if len(signals) >= limit:
            break
    return signals


def _model_reasons(label: str, signals: list[str], prepared: str) -> list[str]:
    """Construit des explications lisibles à partir des signaux du modèle."""
    if label == "legit" and not signals:
        return [_NO_SIGNAL_ML_REASON]

    reasons: list[str] = []
    if label == "spam":
        reasons.append(
            "Le modèle TF-IDF + Naive Bayes classe ce message comme spam "
            "d'après les indices appris sur le corpus."
        )
        for pattern, _weight, reason, _signal in _RULES:
            if pattern.search(prepared) and reason not in reasons:
                reasons.append(reason)
            if len(reasons) >= 8:
                break
    else:
        reasons.append(
            "Le modèle TF-IDF + Naive Bayes ne classe pas ce message comme spam."
        )

    if signals and len(reasons) < 10:
        reasons.append(
            "Indices les plus contributeurs : " + ", ".join(signals[:6]) + "."
        )
    if not reasons:
        reasons.append(_NO_SIGNAL_ML_REASON)
    return [reason[:300] for reason in reasons[:10]]


def _analyze_with_model(message: str, bundle: dict[str, Any]) -> dict[str, Any]:
    vectorizer = bundle["vectorizer"]
    classifier = bundle["classifier"]
    spam_index = int(bundle["spam_index"])
    threshold = float(bundle["threshold"])

    prepared = preprocess(message)
    matrix = vectorizer.transform([prepared])
    probability_spam = min(1.0, max(0.0, float(classifier.predict_proba(matrix)[0, spam_index])))

    # Score indicatif : probabilité de spam au-dessus de la fréquence de base
    # du corpus. Un message sans élément probant obtient 0.0, ce qui évite
    # d'afficher un risque artificiel égal à la prévalence du spam.
    prior = bundle.get("prior")
    if prior is None:
        prior = math.exp(float(classifier.class_log_prior_[spam_index]))
    prior = min(1.0, max(0.0, float(prior)))
    denominator = 1.0 - prior
    score = 0.0 if denominator <= 0.0 else (probability_spam - prior) / denominator
    score = round(min(1.0, max(0.0, score)), 4)

    label = "spam" if probability_spam >= threshold else "legit"
    signals = _top_signals(matrix, classifier, spam_index, vectorizer)
    reasons = _model_reasons(label, signals, prepared)

    return {
        "score": score,
        "label": label,
        "risk_level": risk_level_for_score(score),
        "reasons": reasons,
        "signals": signals[:10],
        "engine": ML_ENGINE_NAME,
    }


def _analyze_heuristic(message: str) -> dict[str, Any]:
    text = message.lower()

    score = 0.0
    reasons: list[str] = []
    signals: list[str] = []

    for pattern, weight, reason, signal in _RULES:
        if pattern.search(text):
            score += weight
            if reason not in reasons:
                reasons.append(reason)
            if signal not in signals:
                signals.append(signal)

    score = round(min(score, 1.0), 4)

    if not reasons:
        reasons.append(_NO_SIGNAL_REASON)

    return {
        "score": score,
        "label": "spam" if score >= SPAM_THRESHOLD else "legit",
        "risk_level": risk_level_for_score(score),
        "reasons": [reason[:300] for reason in reasons[:10]],
        "signals": signals[:10],
        "engine": HEURISTIC_ENGINE_NAME,
    }


def analyze_message(
    message: str, *, engine: str | None = None, model_path: str | None = None
) -> dict[str, Any]:
    """Analyse un message et renvoie une réponse conforme au contrat v1."""
    configured = str(engine or _config_value("ANALYSIS_ENGINE", "auto"))
    path = model_path if model_path is not None else _config_value("MODEL_PATH", "")
    if _select_engine(configured, path) == ML_ENGINE_NAME:
        bundle = _load_model(path)
        if bundle is not None:
            return _analyze_with_model(message, bundle)
    return _analyze_heuristic(message)
