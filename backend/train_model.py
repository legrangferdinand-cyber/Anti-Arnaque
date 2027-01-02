"""Entraînement, calibration et évaluation du classifieur SMS (programmeur B).

Modèle : TfidfVectorizer + MultinomialNB (CDC §8). Le prétraitement est importé
depuis `antiarnaque.analyzer` pour éviter toute divergence entraînement/inférence.

Sources :
- UCI Machine Learning Repository, « SMS Spam Collection v.1 » (Almeida et al.,
  2011), licence CC BY 4.0, https://archive.ics.uci.edu/dataset/228/sms+spam+collection
  Le corpus brut est téléchargé dans `backend/data/` (ignoré par Git) : aucun SMS
  réel n'est commité dans le dépôt.
- `backend/synthetic_examples.json` : exemples français fictifs rédigés pour le
  projet (identifiés comme synthétiques, CC0, sans donnée personnelle).

Usage :
    python backend/train_model.py
    python backend/train_model.py --alpha 0.5 --seed 42
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    fbeta_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

from antiarnaque.analyzer import ML_ENGINE_NAME, preprocess  # noqa: E402

DATASET_URL = "https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip"
DATASET_SHA256 = "1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3"
DATA_DIR = BACKEND_DIR / "data"
MODEL_PATH = BACKEND_DIR / "models" / "spam_model.joblib"
METRICS_PATH = BACKEND_DIR / "models" / "metrics.json"
SYNTHETIC_PATH = BACKEND_DIR / "synthetic_examples.json"

ALPHA_GRID = (0.1, 0.3, 0.5, 1.0)
BETA_FN = 1.5  # les faux négatifs (spam classé legit) sont plus coûteux
RANDOM_STATE = 42


def _vectorizer() -> TfidfVectorizer:
    return TfidfVectorizer(
        sublinear_tf=True,
        ngram_range=(1, 2),
        min_df=2,
        max_features=10000,
        token_pattern=r"(?u)\b\w\w+\b",
    )


def load_uci_corpus() -> list[tuple[str, str]]:
    """Télécharge (avec vérification d'empreinte) et lit le corpus UCI public."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    archive_path = DATA_DIR / "sms+spam+collection.zip"
    text_path = DATA_DIR / "SMSSpamCollection"

    if (
        not archive_path.is_file()
        or hashlib.sha256(archive_path.read_bytes()).hexdigest() != DATASET_SHA256
    ):
        with urllib.request.urlopen(DATASET_URL, timeout=60) as response:
            payload = response.read()
        digest = hashlib.sha256(payload).hexdigest()
        if digest != DATASET_SHA256:
            raise RuntimeError(f"Empreinte du dataset UCI inattendue : {digest}")
        archive_path.write_bytes(payload)
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            archive.extract("SMSSpamCollection", DATA_DIR)

    if not text_path.is_file():
        with zipfile.ZipFile(archive_path) as archive:
            archive.extract("SMSSpamCollection", DATA_DIR)

    rows: list[tuple[str, str]] = []
    for line in text_path.read_text(encoding="utf-8").splitlines():
        if "\t" not in line:
            continue
        label, text = line.split("\t", 1)
        label = label.strip().lower()
        if label in {"spam", "ham"}:
            rows.append((label, text.strip()))
    return rows


def load_synthetic_examples() -> list[tuple[str, str]]:
    payload = json.loads(SYNTHETIC_PATH.read_text(encoding="utf-8"))
    return [
        (item["label"].strip().lower(), item["text"].strip())
        for item in payload["examples"]
    ]


def build_dataset() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for label, text in load_uci_corpus():
        rows.append({"label": label, "text": text, "source": "uci"})
    for label, text in load_synthetic_examples():
        rows.append({"label": label, "text": text, "source": "synthetique_fr"})
    return rows


def metrics_for(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, Any]:
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=["ham", "spam"]).ravel()
    total = tn + fp + fn + tp
    return {
        "samples": int(total),
        "spam_prevalence": round(float((fn + tp) / total), 4) if total else 0.0,
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision_spam": round(
            float(precision_score(y_true, y_pred, pos_label="spam", zero_division=0)), 4
        ),
        "recall_spam": round(
            float(recall_score(y_true, y_pred, pos_label="spam", zero_division=0)), 4
        ),
        "f1_spam": round(
            float(f1_score(y_true, y_pred, pos_label="spam", zero_division=0)), 4
        ),
        "confusion_matrix": {
            "tn_ham_correct": int(tn),
            "fp_ham_as_spam": int(fp),
            "fn_spam_as_ham": int(fn),
            "tp_spam_correct": int(tp),
        },
        "false_positive_rate": round(float(fp / (fp + tn)), 4) if fp + tn else 0.0,
        "false_negative_rate": round(float(fn / (fn + tp)), 4) if fn + tp else 0.0,
    }


def best_threshold(y_true: np.ndarray, probabilities: np.ndarray) -> float:
    """Choisit le seuil sur la validation en maximisant F_beta (beta=1.5)."""
    candidates = np.unique(np.concatenate(([0.5], probabilities)))
    best_score = -1.0
    best_value = 0.5
    for candidate in candidates:
        y_pred = np.where(probabilities >= candidate, "spam", "ham")
        score = fbeta_score(
            y_true, y_pred, beta=BETA_FN, pos_label="spam", zero_division=0
        )
        # En cas d'égalité, privilégier le seuil le plus élevé (moins de faux positifs).
        if score > best_score + 1e-12 or (
            abs(score - best_score) <= 1e-12 and candidate > best_value
        ):
            best_score = score
            best_value = float(candidate)
    return round(best_value, 4)


def evaluate_subsets(
    rows: list[dict[str, str]], probabilities: np.ndarray, threshold: float
) -> dict[str, Any]:
    y_true = np.array([row["label"] for row in rows])
    y_pred = np.where(probabilities >= threshold, "spam", "ham")
    report: dict[str, Any] = {"all": metrics_for(y_true, y_pred), "by_source": {}}
    for source in sorted({row["source"] for row in rows}):
        mask = np.array([row["source"] == source for row in rows])
        report["by_source"][source] = metrics_for(y_true[mask], y_pred[mask])
    report["at_default_threshold_0_5"] = metrics_for(
        y_true, np.where(probabilities >= 0.5, "spam", "ham")
    )
    return report


def describe_false_negatives(
    rows: list[dict[str, str]], probabilities: np.ndarray, threshold: float
) -> list[dict[str, Any]]:
    """Décrit les SPAM→HAM sans recopier le contenu brut des messages."""
    false_negatives = []
    for row, prob in zip(rows, probabilities):
        if row["label"] == "spam" and prob < threshold:
            tokens = [token for token in preprocess(row["text"]).split() if len(token) > 3]
            false_negatives.append(
                {
                    "source": row["source"],
                    "probability_spam": round(float(prob), 4),
                    "top_terms": tokens[:8],
                }
            )
    false_negatives.sort(key=lambda item: item["probability_spam"], reverse=True)
    return false_negatives[:10]


def train(args: argparse.Namespace) -> dict[str, Any]:
    rows = build_dataset()
    texts = [preprocess(row["text"]) for row in rows]
    labels = np.array([row["label"] for row in rows])

    # Séparation stricte avant tout apprentissage (stratifiée, reproductible).
    train_idx, test_idx = train_test_split(
        np.arange(len(rows)),
        test_size=0.20,
        stratify=labels,
        random_state=args.seed,
    )
    y_train = labels[train_idx]
    test_rows = [rows[i] for i in test_idx]

    # Validation interne issue uniquement du jeu d'entraînement : le jeu de test
    # ne sert jamais à choisir alpha ni le seuil de décision.
    subtrain_idx, val_idx = train_test_split(
        np.arange(len(train_idx)),
        test_size=0.20,
        stratify=y_train,
        random_state=args.seed,
    )
    subtrain_texts = [texts[i] for i in train_idx[subtrain_idx]]
    y_subtrain = y_train[subtrain_idx]
    val_texts = [texts[i] for i in train_idx[val_idx]]
    y_val = y_train[val_idx]

    alphas = (args.alpha,) if args.alpha is not None else ALPHA_GRID
    alpha_candidates: list[dict[str, Any]] = []
    best: dict[str, Any] | None = None
    for alpha in alphas:
        vectorizer = _vectorizer()
        x_subtrain = vectorizer.fit_transform(subtrain_texts)
        classifier = MultinomialNB(alpha=alpha, fit_prior=True).fit(x_subtrain, y_subtrain)
        spam_index = list(classifier.classes_).index("spam")
        val_probabilities = classifier.predict_proba(
            vectorizer.transform(val_texts)
        )[:, spam_index]
        threshold = best_threshold(y_val, val_probabilities)
        val_pred = np.where(val_probabilities >= threshold, "spam", "ham")
        val_fbeta = float(
            fbeta_score(y_val, val_pred, beta=BETA_FN, pos_label="spam", zero_division=0)
        )
        candidate = {
            "alpha": alpha,
            "threshold": threshold,
            "validation_fbeta": round(val_fbeta, 4),
            "validation": metrics_for(y_val, val_pred),
        }
        alpha_candidates.append(candidate)
        if best is None or val_fbeta > best["validation_fbeta"]:
            best = candidate

    assert best is not None
    # Entraînement final sur tout le jeu d'entraînement, avec les réglages mesurés.
    vectorizer = _vectorizer()
    x_train = vectorizer.fit_transform([texts[i] for i in train_idx])
    classifier = MultinomialNB(alpha=best["alpha"], fit_prior=True).fit(x_train, y_train)
    spam_index = list(classifier.classes_).index("spam")
    threshold = best["threshold"]

    test_probabilities = classifier.predict_proba(
        vectorizer.transform([texts[i] for i in test_idx])
    )[:, spam_index]
    test_report = evaluate_subsets(test_rows, test_probabilities, threshold)

    bundle = {
        "version": "1.0",
        "engine": ML_ENGINE_NAME,
        "vectorizer": vectorizer,
        "classifier": classifier,
        "spam_index": spam_index,
        "threshold": threshold,
        "prior": float(np.exp(classifier.class_log_prior_[spam_index])),
        "training": {
            "dataset_uci": DATASET_URL,
            "dataset_uci_license": "CC BY 4.0",
            "synthetic_examples": "backend/synthetic_examples.json (CC0)",
            "preprocessing": "antiarnaque.analyzer.preprocess",
            "random_state": args.seed,
            "test_size": 0.20,
            "validation_size_of_train": 0.20,
            "alpha": best["alpha"],
            "threshold_rule": f"max F{BETA_FN:g} sur validation interne",
            "samples_total": len(rows),
            "samples_train": len(train_idx),
            "samples_test": len(test_idx),
            "vocabulary_size": len(vectorizer.vocabulary_),
        },
        "validation": {
            "alpha_grid": list(alphas),
            "selected": best,
            "all_alphas": alpha_candidates,
        },
    }
    # Aucun message brut n'est sérialisé dans l'artefact.
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, MODEL_PATH, compress=3)

    metrics = {
        "model": ML_ENGINE_NAME,
        "artifact": "backend/models/spam_model.joblib",
        "dataset": {
            "uci_samples": sum(1 for row in rows if row["source"] == "uci"),
            "synthetic_fr_samples": sum(
                1 for row in rows if row["source"] == "synthetique_fr"
            ),
            "spam_prevalence_all": round(float(np.mean(labels == "spam")), 4),
        },
        "selection": {
            "alpha": best["alpha"],
            "threshold": threshold,
            "validation_fbeta": best["validation_fbeta"],
            "alpha_comparison": alpha_candidates,
        },
        "test": test_report,
        "false_negatives_spam_as_ham": describe_false_negatives(
            test_rows, test_probabilities, threshold
        ),
    }
    METRICS_PATH.write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--alpha", type=float, default=None, help="Forcer alpha de MultinomialNB"
    )
    parser.add_argument("--seed", type=int, default=RANDOM_STATE)
    args = parser.parse_args()
    print(json.dumps(train(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
