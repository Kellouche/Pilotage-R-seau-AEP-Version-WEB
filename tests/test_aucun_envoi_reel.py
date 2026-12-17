"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-17
Date de modification : 2026-12-17
Objet : Preuve que la suite de tests n'envoie rien : variables d'envoi vidées par
        tests/conftest.py, fonctions d'email en mode consigné sans ouverture de connexion SMTP,
        notificateur WhatsApp non configuré.
"""

import os
import smtplib

import pytest

import core.whatsapp_notifier as whatsapp
from core.mailer import send_activation_email
from tests.conftest import VARIABLES_ENVOI


@pytest.fixture
def smtp_interdit(monkeypatch):
    def refuser(*args, **kwargs):
        raise AssertionError("Connexion SMTP ouverte pendant les tests")
    monkeypatch.setattr(smtplib, "SMTP", refuser)
    monkeypatch.setattr(smtplib, "SMTP_SSL", refuser)


def test_variables_envoi_videes():
    assert [nom for nom in VARIABLES_ENVOI if os.environ.get(nom)] == []


def test_email_activation_consigne_sans_envoi(smtp_interdit):
    envoye, statut = send_activation_email(
        to_email="destinataire@regie-eaux.test",
        full_name="Destinataire test",
        activation_url="http://127.0.0.1:5000/verify/jeton",
    )
    assert envoye is True
    assert statut == "dev_logged"


def test_whatsapp_non_configure():
    assert whatsapp.is_configured() is False
