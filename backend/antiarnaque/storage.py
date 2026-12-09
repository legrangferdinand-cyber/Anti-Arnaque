"""Stockage des signalements anonymisés."""

from __future__ import annotations

from dataclasses import dataclass
import uuid


@dataclass(frozen=True)
class Report:
    """Signalement validé : aucune donnée brute du message n'est conservée."""

    message_hash: str
    score: float
    reason: str
    timestamp: int


class ReportStorage:
    """Interface minimale ; C pourra fournir une implémentation Firestore."""

    def save(self, report: Report) -> str:
        """Enregistre un signalement et renvoie son identifiant technique."""
        raise NotImplementedError


class InMemoryReportStorage(ReportStorage):
    """Stockage mémoire de développement, en attendant Firestore (C).

    Les signalements sont perdus au redémarrage. Les doublons de hash sont
    volontairement acceptés : plusieurs utilisateurs peuvent signaler le même
    contenu.
    """

    def __init__(self) -> None:
        self._reports: dict[str, Report] = {}

    def save(self, report: Report) -> str:
        report_id = f"report_{uuid.uuid4().hex}"
        self._reports[report_id] = report
        return report_id

    def __len__(self) -> int:
        return len(self._reports)
