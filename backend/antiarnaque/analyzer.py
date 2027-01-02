"""Analyse heuristique temporaire des SMS.

Implémentation minimale et déterministe, utilisée par A3 en attendant le
pipeline TF-IDF + MultinomialNB du programmeur B. Le message est traité en
mémoire uniquement : il n'est ni stocké ni journalisé en clair.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

ENGINE_NAME = "heuristique"
# Nom du moteur ML produit par `backend/train_model.py` (branché en B3).
ML_ENGINE_NAME = "tfidf+nnb"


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


# Un score >= ce seuil classe le message comme spam.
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


def risk_level_for_score(score: float) -> str:
    """Applique les seuils identiques à `RiskLevel.fromScore()` (Android)."""
    if not 0.0 <= score <= 1.0:
        raise ValueError("Le score doit être compris entre 0.0 et 1.0.")
    if score < 0.40:
        return "FAIBLE"
    if score < 0.75:
        return "MOYEN"
    return "ELEVE"


def active_engine_name(configured_engine: str = "auto") -> str:
    """Renvoie le moteur réellement utilisé.

    Tant que le modèle de B n'est pas livré, le mode `ml` replie sur
    l'heuristique. Le nom renvoyé reste conforme au contrat (<= 64 caractères).
    """
    del configured_engine  # réservé au futur moteur ML
    return ENGINE_NAME


def analyze_message(message: str) -> dict[str, Any]:
    """Analyse un message et renvoie une réponse conforme au contrat v1."""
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
        "engine": ENGINE_NAME,
    }
