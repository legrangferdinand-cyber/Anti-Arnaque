"""Moteurs d'analyse des SMS.

Deux implémentations partagent la même sortie, conforme à `docs/API_CONTRACT.md` :

- `HeuristicAnalyzer` : règles explicables, sans dépendance ML, utilisée par défaut
  et comme repli si un modèle est absent ou illisible ;
- `MlAnalyzer` : classifieur scikit-learn sérialisé (joblib) si un modèle est fourni
  via `MODEL_PATH`.

Aucun message brut n'est journalisé ni stocké par le backend.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Pattern

logger = logging.getLogger(__name__)

BASE_SCORE = 0.03
MAX_SCORE = 0.99
MEDIUM_THRESHOLD = 0.40
HIGH_THRESHOLD = 0.75


def normalize_text(value: str) -> str:
    """Minuscules, sans accents, espaces normalisés (même logique que le client Android)."""
    decomposed = unicodedata.normalize("NFD", value.lower())
    without_marks = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", without_marks).strip()


def risk_level_for(score: float) -> str:
    """Seuils alignés sur RiskLevel.toScore() côté Android."""
    if score >= HIGH_THRESHOLD:
        return "ELEVE"
    if score >= MEDIUM_THRESHOLD:
        return "MOYEN"
    return "FAIBLE"


@dataclass(frozen=True)
class Analysis:
    score: float
    label: str
    risk_level: str
    reasons: list[str]
    signals: list[str]
    engine: str

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "label": self.label,
            "risk_level": self.risk_level,
            "reasons": list(self.reasons),
            "signals": list(self.signals),
            "engine": self.engine,
        }


@dataclass(frozen=True)
class Rule:
    weight: float
    reason: str
    keywords: tuple[str, ...] = field(default=())
    regex: Pattern[str] | None = None


RULES: tuple[Rule, ...] = (
    Rule(
        0.32,
        "Promesse de gain ou de récompense inhabituelle",
        keywords=(
            "gagn", "gagnant", "loterie", "jackpot", "vous avez gagn",
            "congrat", "winner", "recompense", "cadeau", "gratuit", "prix",
        ),
    ),
    Rule(
        0.24,
        "Demande de code confidentiel / OTP",
        keywords=(
            "envoyez le code", "envoie le code", "partagez le code",
            "donnez le code", "communiquez le code", "code recu",
            "code de validation recu", "code otp", "mot de passe",
            "code confidentiel", "numero pin",
        ),
    ),
    Rule(
        0.22,
        "Demande de paiement ou de transfert d'argent",
        keywords=(
            "mobile money", "orange money", "mtn money", "airtel money",
            "wave", "paiement", "payez", "paye ", "transferez", "transfert",
            "envoyez de l'argent", "frais de", "commission",
        ),
    ),
    Rule(
        0.18,
        "Urgence artificielle pour forcer la décision",
        keywords=(
            "urgent", "immediat", "maintenant", "derniere chance",
            "expire", "24h", "aujourd'hui", "vite", "sans attendre",
        ),
    ),
    Rule(
        0.18,
        "Usurpation d'identité (agent, banque, service client)",
        keywords=(
            "agent", "service client", "banque", "police", "admin",
            "responsable", "operateur", "direction",
        ),
    ),
    Rule(
        0.20,
        "Menace de blocage ou de sanction",
        keywords=(
            "compte bloque", "suspendu", "desactive", "desactivation",
            "arrestation", "amende", "arret", "perte de votre compte",
        ),
    ),
    Rule(
        0.14,
        "Demande d'informations personnelles",
        keywords=(
            "nom complet", "date de naissance", "numero de carte",
            "informations bancaires", "vos donnees", "identite",
        ),
    ),
    Rule(
        0.20,
        "Lien raccourci ou lien externe suspect",
        regex=re.compile(r"https?://|bit\.ly|tinyurl|t\.me|wa\.me|cutt\.ly", re.IGNORECASE),
    ),
    Rule(
        0.10,
        "Numéro à composition rapide ou longue suite de chiffres",
        regex=re.compile(r"\b[0-9]{6,}\b"),
    ),
)


def _contains_word(normalized: str, keyword: str) -> bool:
    """Évite les faux positifs du type « prix » dans « exprime »."""
    word = normalize_text(keyword)
    if not word or word not in normalized:
        return False
    if len(word) >= 6 or " " in word:
        return True
    return re.search(
        rf"(^|[^a-z0-9]){re.escape(word)}([^a-z0-9]|$)", normalized
    ) is not None


class HeuristicAnalyzer:
    """Classifieur à règles, explicable et utilisable hors ligne."""

    def __init__(self, engine_name: str = "heuristique-backend") -> None:
        self.engine_name = engine_name

    def analyze(self, message: str) -> Analysis:
        normalized = normalize_text(message)
        score = BASE_SCORE
        reasons: list[str] = []
        signals: list[str] = []
        seen: set[str] = set()

        for rule in RULES:
            matched = False
            if rule.keywords:
                for keyword in rule.keywords:
                    if _contains_word(normalized, keyword):
                        matched = True
                        if keyword not in seen:
                            seen.add(keyword)
                            signals.append(keyword)
            elif rule.regex is not None and rule.regex.search(normalized):
                matched = True
                if rule.reason not in seen:
                    seen.add(rule.reason)
                    signals.append(rule.reason)

            if matched:
                score += rule.weight
                reasons.append(rule.reason)

        score = round(min(MAX_SCORE, score), 4)
        level = risk_level_for(score)
        return Analysis(
            score=score,
            label="spam" if level == "ELEVE" else "legit",
            risk_level=level,
            reasons=reasons or ["Aucun signal d'arnaque connu détecté."],
            signals=signals[:8],
            engine=self.engine_name,
        )


class MlAnalyzer:
    """Classifieur scikit-learn optionnel, chargé depuis un fichier joblib."""

    def __init__(self, model_path: str, engine_name: str = "modele-ml") -> None:
        try:
            import joblib
        except ImportError as exc:  # pragma: no cover - dépend de l'installation
            raise RuntimeError(
                "joblib/scikit-learn est requis pour charger un modèle ML "
                "(pip install -r requirements-ml.txt)."
            ) from exc

        path = Path(model_path)
        if not path.is_file():
            raise FileNotFoundError(f"Modèle introuvable : {path}")

        self.model = joblib.load(path)
        if not hasattr(self.model, "predict_proba"):
            raise TypeError("Le modèle doit exposer predict_proba().")
        self.engine_name = engine_name

    def analyze(self, message: str) -> Analysis:
        probabilities = self.model.predict_proba([message])
        row = probabilities[0]
        # Classe positive = "spam" (index 1). Un modèle mono-classe renvoie une colonne.
        score = float(row[1]) if len(row) > 1 else float(row[0])
        score = round(max(0.0, min(1.0, score)), 4)

        level = risk_level_for(score)
        heuristic = HeuristicAnalyzer().analyze(message)
        return Analysis(
            score=score,
            label="spam" if score >= 0.5 else "legit",
            risk_level=level,
            reasons=[
                f"Classification d'un modèle supervisé (score {score:.2f}).",
                *heuristic.reasons,
            ],
            # Les signaux lexicaux restent affichés pour la transparence.
            signals=heuristic.signals,
            engine=self.engine_name,
        )


def build_analyzer(config: Mapping) -> HeuristicAnalyzer | MlAnalyzer:
    """Choisit le moteur selon ANALYSIS_ENGINE / MODEL_PATH."""
    mode = str(config.get("ANALYSIS_ENGINE", "auto")).strip().lower()
    model_path = str(config.get("MODEL_PATH", "")).strip()
    engine_name = str(config.get("ENGINE_NAME", "")).strip()

    if mode not in {"auto", "heuristic", "ml"}:
        raise ValueError(
            "ANALYSIS_ENGINE doit valoir 'auto', 'heuristic' ou 'ml'."
        )

    if mode == "ml" and not model_path:
        raise RuntimeError(
            "ANALYSIS_ENGINE=ml mais la variable MODEL_PATH n'est pas définie."
        )

    if mode in {"auto", "ml"} and model_path:
        try:
            analyzer = MlAnalyzer(
                model_path, engine_name or "modele-ml"
            )
            logger.info("Moteur d'analyse : modèle ML (%s)", model_path)
            return analyzer
        except Exception as exc:
            if mode == "ml":
                raise RuntimeError(
                    f"ANALYSIS_ENGINE=ml mais le modèle est indisponible : {exc}"
                ) from exc
            logger.warning(
                "Modèle ML indisponible (%s), repli sur l'heuristique.", exc
            )

    logger.info("Moteur d'analyse : heuristique explicable")
    return HeuristicAnalyzer(engine_name or "heuristique-backend")
