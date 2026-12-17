"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-17
Date de modification : 2026-12-17
Objet : Configuration commune de la suite de tests : aucun envoi réel (email SMTP, WhatsApp
        Twilio) pendant les tests, quel que soit le contenu du fichier .env chargé par
        core/app_config.py. Les fonctions d'envoi passent alors dans leur mode « consigné »
        (core/mailer.py : statut « dev_logged » ; core/whatsapp_notifier.py : non configuré).
"""

import smtplib

import pytest

VARIABLES_ENVOI = (
    "MAIL_SERVER", "SMTP_HOST", "MAIL_USERNAME", "SMTP_USER", "MAIL_PASSWORD", "SMTP_PASSWORD",
    "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN",
)


@pytest.fixture(autouse=True)
def aucun_envoi_reel(monkeypatch):
    """Neutralise tout envoi réel pour chaque test."""
    for nom in VARIABLES_ENVOI:
        monkeypatch.delenv(nom, raising=False)
    # Le notificateur WhatsApp copie ses identifiants à l'import : on les vide aussi.
    import core.whatsapp_notifier as whatsapp
    monkeypatch.setattr(whatsapp, "TWILIO_ACCOUNT_SID", "", raising=False)
    monkeypatch.setattr(whatsapp, "TWILIO_AUTH_TOKEN", "", raising=False)

    # Filet de sécurité : toute tentative de connexion SMTP réelle est refusée et enregistrée,
    # puis fait échouer le test, même si le code appelant intercepte l'erreur (core/mailer.py
    # consigne ses échecs). Un test qui simule l'envoi remplace ces classes par ses propres
    # doublures, qui l'emportent.
    tentatives = []

    def connexion_interdite(*args, **kwargs):
        tentatives.append(args[:1])
        raise RuntimeError("Connexion SMTP réelle interdite pendant les tests")
    monkeypatch.setattr(smtplib, "SMTP", connexion_interdite)
    monkeypatch.setattr(smtplib, "SMTP_SSL", connexion_interdite)

    yield

    assert not tentatives, f"Tentative d'envoi SMTP réel pendant le test : {tentatives}"
