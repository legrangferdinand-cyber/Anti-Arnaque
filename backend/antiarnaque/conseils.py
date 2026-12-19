"""Contenu statique et versionné des conseils de prévention (CDC EF-09).

Les identifiants (`id`) sont des slugs stables : les renommer casserait les
clients qui les référencent. Toute modification du contenu doit incrémenter
`CONSEILS_VERSION`.
"""

from __future__ import annotations

from typing import Any

CONSEILS_VERSION = "1.0"

# 7 conseils couvrant OTP/PIN, liens, Mobile Money, urgence, usurpation
# d'identité, données personnelles et vérification auprès d'un proche.
CONSEILS: tuple[dict[str, Any], ...] = (
    {
        "id": "code-confidentiel",
        "titre": "Ne partagez jamais un code reçu par SMS",
        "texte": (
            "Aucun service légitime ne vous demandera un code de validation, "
            "un PIN ou un mot de passe par SMS ou par téléphone. Un tel code "
            "ne sert qu'à vous authentifier : ne le communiquez à personne."
        ),
        "categorie": "code",
    },
    {
        "id": "lien-suspect",
        "titre": "Vérifiez les liens avant de cliquer",
        "texte": (
            "Méfiez-vous des liens raccourcis et des adresses qui imitent un "
            "service connu. En cas de doute, ouvrez l'application ou le site "
            "officiel vous-même au lieu de suivre le lien reçu."
        ),
        "categorie": "lien",
    },
    {
        "id": "paiement-mobile-money",
        "titre": "N'envoyez pas d'argent sous la pression",
        "texte": (
            "Un gain, un remboursement ou un proche en difficulté ne doivent "
            "jamais vous pousser à transférer de l'argent en urgence par "
            "Mobile Money. Vérifiez toujours la demande par un autre canal."
        ),
        "categorie": "paiement",
    },
    {
        "id": "urgence-pression",
        "titre": "Méfiez-vous des messages qui créent l'urgence",
        "texte": (
            "Les escrocs poussent à agir vite pour empêcher toute vérification. "
            "Prenez le temps de respirer : un compte bloqué ou une amende n'a "
            "pas besoin d'être réglé en quelques minutes par SMS."
        ),
        "categorie": "urgence",
    },
    {
        "id": "usurpation-identite",
        "titre": "Un service officiel ne réclame pas vos accès",
        "texte": (
            "Une banque, un opérateur ou une administration ne vous demande "
            "jamais votre mot de passe, votre PIN ou vos identifiants par SMS. "
            "En cas de doute, contactez le service par un numéro officiel."
        ),
        "categorie": "usurpation",
    },
    {
        "id": "donnees-personnelles",
        "titre": "Ne divulguez pas vos données personnelles",
        "texte": (
            "Ne répondez pas aux demandes de numéro de pièce d'identité, de "
            "date de naissance, de coordonnées bancaires ou de contacts par "
            "SMS. Ces informations servent souvent à usurper votre identité."
        ),
        "categorie": "donnees",
    },
    {
        "id": "verifier-avec-un-proche",
        "titre": "Demandez un avis avant de répondre",
        "texte": (
            "Si un message vous inquiète, parlez-en à un proche de confiance "
            "ou signalez-le. Une seconde opinion suffit souvent à repérer une "
            "arnaque avant de cliquer ou de payer."
        ),
        "categorie": "verification",
    },
)


def get_conseils() -> dict[str, Any]:
    """Retourne le contenu prêt à sérialiser, sans exposer la constante."""
    return {
        "version": CONSEILS_VERSION,
        "conseils": [dict(conseil) for conseil in CONSEILS],
    }
