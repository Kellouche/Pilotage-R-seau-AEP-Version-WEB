"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Changement de l'adresse de connexion en deux temps. L'ancienne adresse reste valable tant que le lien envoyé à la
        nouvelle n'a pas été confirmé : une faute de frappe n'enferme plus personne dehors. L'ancienne est prévenue.
"""

from __future__ import annotations

import hmac
import html
import logging
from typing import Optional

from itsdangerous import BadSignature
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.auth import empreinte_mot_de_passe
from core.mailer import _envoyer_email, _get_serializer, _nom_affichable
from core.models import User

logger = logging.getLogger(__name__)

SEL = "hydropilot-changement-adresse"
VALIDITE_S = 24 * 3600


def creer_jeton(user: User, nouvelle: str) -> str:
    """Jeton lié à l'adresse et au mot de passe du moment : il ne sert plus dès que l'un des deux change."""
    return _get_serializer(salt=SEL).dumps({"uid": str(user.id), "de": user.email, "vers": nouvelle,
                                            "pwd": empreinte_mot_de_passe(user.password_hash)})


def lire_jeton(session: Session, jeton: str) -> Optional[tuple[User, str]]:
    """Compte et nouvelle adresse si le lien est encore valable, sinon None."""
    try:
        charge = _get_serializer(salt=SEL).loads(jeton, max_age=VALIDITE_S)
        user = session.get(User, charge["uid"])
        if (user and user.is_active and user.email == charge["de"]
                and hmac.compare_digest(empreinte_mot_de_passe(user.password_hash), str(charge["pwd"]))):
            return user, str(charge["vers"])
    except (BadSignature, KeyError, TypeError):
        pass
    return None


def adresse_prise(session: Session, adresse: str, sauf_id: str) -> bool:
    return session.execute(select(User.id).where(User.email == adresse, User.id != sauf_id)).first() is not None


def _corps(titre: str, bonjour: str, texte: str, bouton: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="fr">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body style="margin:0;padding:24px;background:#edf1f5;font-family:Segoe UI,Arial,sans-serif;color:#0b1c2e;">
<div style="max-width:560px;margin:0 auto;background:#ffffff;border-radius:12px;padding:32px;font-size:15px;line-height:1.5;">
<h1 style="margin:0 0 16px;font-size:20px;">{titre}</h1>
<p>Bonjour {bonjour},</p>
<p>{texte}</p>
{bouton}
</div>
</body>
</html>"""


def envoyer_confirmation(nom: str, nouvelle: str, lien: str) -> tuple[bool, str]:
    bonjour = _nom_affichable(nom)
    texte = ("Vous avez demandé à utiliser cette adresse pour vous connecter à HydroPilot. Confirmez-la avec ce lien, valable "
             "24 heures. Sans confirmation, votre adresse actuelle reste en place.")
    bouton = (f'<p><a href="{html.escape(lien)}" style="display:inline-block;padding:12px 20px;border-radius:8px;'
              'background:#0b7a85;color:#ffffff;text-decoration:none;font-weight:600;">Confirmer cette adresse</a></p>')
    return _envoyer_email(nouvelle, "HydroPilot — Confirmez votre nouvelle adresse",
                          f"Bonjour {bonjour},\n\n{texte}\n\n{lien}\n\nL'équipe HydroPilot\n",
                          _corps("Confirmez votre nouvelle adresse", html.escape(bonjour), texte, bouton),
                          "Confirmation d'adresse", lien)


def prevenir_ancienne(nom: str, ancienne: str, nouvelle: str) -> None:
    """Le titulaire est prévenu à son ancienne adresse, une fois le changement fait ; un échec d'envoi ne l'annule pas."""
    bonjour = _nom_affichable(nom)
    texte = (f"L'adresse de connexion de votre compte HydroPilot est maintenant {nouvelle}. Si vous n'êtes pas à l'origine de ce "
             "changement, contactez sans attendre l'administrateur de votre organisation ou le support.")
    _envoyer_email(ancienne, "HydroPilot — Votre adresse de connexion a changé",
                   f"Bonjour {bonjour},\n\n{texte}\n\nL'équipe HydroPilot\n",
                   _corps("Votre adresse de connexion a changé", html.escape(bonjour), html.escape(texte)),
                   "Avis de changement d'adresse", "-")
