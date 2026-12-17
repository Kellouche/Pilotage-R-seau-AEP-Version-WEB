"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-17
Date de modification : 2026-12-17
Objet : Garde-fou de core/mailer.py : aucun envoi réel vers un domaine réservé (RFC 2606 et
        6761), même avec un SMTP configuré ; les vraies adresses partent normalement ; le statut
        renvoyé n'est jamais « dev_logged » (qui déverrouille l'activation en un clic).
"""

import smtplib

import pytest

from core.mailer import (
    STATUT_DOMAINE_RESERVE,
    est_domaine_reserve,
    send_activation_email,
    send_commercial_quote_email,
    send_license_approved_email,
)


@pytest.mark.parametrize("adresse", [
    "compte@regie-eaux.test", "a@b.local", "x@localhost", "x@exemple.invalid", "x@site.example",
    "x@example.com", "x@sous.example.org", "X@REGIE-EAUX.TEST", "x@regie-eaux.test.",
])
def test_domaines_reserves_reconnus(adresse):
    assert est_domaine_reserve(adresse) is True


@pytest.mark.parametrize("adresse", [
    "direction.technique@regie-eaux.dz", "prenom.nom@univ-exemple.dz", "contact@gmail.com",
    "x@testing.com", "x@latest.dz", "x@example.dz", "x@localhost.dz", "", "sans-arobase",
])
def test_vraies_adresses_non_bloquees(adresse):
    assert est_domaine_reserve(adresse) is False


class FauxSMTP:
    """Doublure SMTP : enregistre les envois sans aucune connexion réseau."""
    envois = []

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def starttls(self, *args, **kwargs):
        pass

    def login(self, *args, **kwargs):
        pass

    def send_message(self, message, *args, **kwargs):
        FauxSMTP.envois.append(message["To"])

    def sendmail(self, expediteur, destinataires, *args, **kwargs):
        FauxSMTP.envois.append(destinataires)


@pytest.fixture
def smtp_configure(monkeypatch):
    """SMTP configuré (serveur fictif) et doublure à la place de la connexion réelle."""
    monkeypatch.setenv("MAIL_SERVER", "smtp.serveur.invalid")
    monkeypatch.setenv("MAIL_USERNAME", "expediteur")
    monkeypatch.setenv("MAIL_PASSWORD", "inutilise")
    FauxSMTP.envois = []
    monkeypatch.setattr(smtplib, "SMTP", FauxSMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FauxSMTP)
    return FauxSMTP


def test_activation_vers_domaine_reserve_non_envoyee(smtp_configure):
    envoye, statut = send_activation_email("compte@regie-eaux.test", "Compte", "http://127.0.0.1/a")
    assert statut == STATUT_DOMAINE_RESERVE != "dev_logged"
    assert envoye is True
    assert smtp_configure.envois == []


def test_activation_vers_vraie_adresse_envoyee(smtp_configure):
    envoye, statut = send_activation_email("direction@regie-eaux.dz", "Direction", "http://127.0.0.1/a")
    assert (envoye, statut) == (True, "sent")
    assert len(smtp_configure.envois) == 1


def test_licence_vers_domaine_reserve_non_envoyee(smtp_configure):
    _, statut = send_license_approved_email(
        to_email="client@bet.local", full_name="Client", org_name="BET", order_ref="BC-2026-REGIE-001",
        plan_name="BET", duration_months=12, license_token="HP-LIC-BET-2026-XXXX",
    )
    assert statut == STATUT_DOMAINE_RESERVE
    assert smtp_configure.envois == []


def test_devis_vers_domaine_reserve_non_envoye(smtp_configure):
    _, statut = send_commercial_quote_email(
        to_email="achats@regie.example", full_name="Achats", org_name="Régie", doc_type="devis",
        doc_ref="DV-2026-001", plan_name="BET", duration_months=12, pdf_bytes=b"%PDF-1.4",
    )
    assert statut == STATUT_DOMAINE_RESERVE
    assert smtp_configure.envois == []
