"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Les liens des courriels viennent du réglage ADRESSE_SITE, jamais de l'en-tête Host envoyé par le visiteur.
"""

import threading
import time

import pytest

from core import limite_tentatives, mailer
from core.auth import create_user_with_org
from core.database import get_db_session, init_db
from hydropilot import create_app

CLIENT, SITE, PIEGE = "client@regie-eaux.test", "https://pilotage.regie-eaux.test", "site-pirate.test"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'adresse_site.db'}")
    monkeypatch.setenv("FLASK_ENV", "testing")
    monkeypatch.delenv("ADRESSE_SITE", raising=False)
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    limite_tentatives.COURRIELS.vider()
    application = create_app("testing")
    init_db()
    with get_db_session() as session:
        create_user_with_org(session=session, email=CLIENT, password="Essai-2026-solide!", full_name="Ingénieur", org_name="Régie test")
        create_user_with_org(session=session, email="nouveau@regie-eaux.test", password="Essai-2026-solide!", full_name="Nouveau",
                             org_name="Régie neuve", is_active=False, email_verified=False)
    yield application
    limite_tentatives.COURRIELS.vider()


@pytest.fixture
def courriers(monkeypatch):
    """Messages réellement remis au serveur de courriel (simulé)."""
    recus = []

    class Serveur:
        def __init__(self, *_, **__): pass
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def starttls(self): pass
        def login(self, *_): pass
        def sendmail(self, _de, _a, message):
            import email
            recus.append("".join(p.get_payload(decode=True).decode("utf-8") for p in email.message_from_string(message).walk()
                                 if not p.is_multipart()))

    monkeypatch.setenv("MAIL_SERVER", "smtp.essai")
    monkeypatch.setenv("MAIL_USERNAME", "essai")
    monkeypatch.setattr(mailer.smtplib, "SMTP", Serveur)
    monkeypatch.setattr(mailer, "_envoi_bloque_domaine_reserve", lambda *_: False)
    return recus


DEMANDES = [("/forgot_password", CLIENT), ("/resend-verification", "nouveau@regie-eaux.test")]


@pytest.mark.parametrize("route, adresse", DEMANDES)
def test_un_faux_host_ne_detourne_pas_le_lien(app, courriers, monkeypatch, route, adresse):
    """Le client recevait un vrai courriel dont le lien, jeton compris, menait au site choisi par l'attaquant."""
    monkeypatch.setenv("ADRESSE_SITE", SITE + "/")
    app.test_client().post(route, data={"email": adresse}, headers={"Host": PIEGE})
    assert len(courriers) == 1
    assert PIEGE not in courriers[0]
    assert SITE + "/" in courriers[0] and SITE + "//" not in courriers[0]


@pytest.mark.parametrize("route, adresse", DEMANDES)
def test_en_production_sans_adresse_aucun_lien_ne_part(app, courriers, caplog, route, adresse):
    app.config["ENVIRONMENT"] = "production"
    app.test_client().post(route, data={"email": adresse}, headers={"Host": PIEGE})
    assert courriers == []
    assert "ADRESSE_SITE" in caplog.text


def test_en_local_le_lien_reste_utilisable_sans_reglage(app, courriers):
    app.test_client().post("/forgot_password", data={"email": CLIENT}, headers={"Host": "127.0.0.1:5000"})
    assert "http://127.0.0.1:5000/reset_password/" in courriers[0]


@pytest.mark.parametrize("suite, attendu", [
    ("/profile", "/profile"), ("/profile?onglet=1", "/profile?onglet=1"),
    *[(piege, "/projects") for piege in ("//pirate.test", "///pirate.test", "/\\pirate.test", "\\\\pirate.test", "http:///pirate.test",
                                         "http:pirate.test", "https://pirate.test", "/\t/pirate.test", "javascript:alert(1)")],
])
def test_apres_connexion_on_reste_sur_le_site(app, suite, attendu):
    """« ///site » passait le contrôle, et le navigateur quittait HydroPilot juste après une vraie connexion."""
    reponse = app.test_client().post("/login", query_string={"next": suite}, data={"email": CLIENT, "password": "Essai-2026-solide!"})
    assert reponse.status_code == 302
    assert reponse.headers["Location"].startswith(attendu)


def test_mot_de_passe_oublie_repond_sans_attendre_le_courriel(app, monkeypatch):
    """Attendre le serveur de courriel pour les seuls comptes existants permettait de les reconnaître au chronomètre."""
    from web_core import web_routes_auth
    parti, libere = threading.Event(), threading.Event()

    def lent(*_):
        parti.set()
        libere.wait(10)
        return True, "sent"

    monkeypatch.setattr(web_routes_auth, "send_password_reset_email", lent)
    app.testing = False
    try:
        debut = time.monotonic()
        reponse = app.test_client().post("/forgot_password", data={"email": CLIENT})
        assert reponse.status_code == 302 and time.monotonic() - debut < 5
        assert parti.wait(5), "le courriel doit tout de même partir"
    finally:
        libere.set()


def test_reglages_absents_signales_au_demarrage(monkeypatch, caplog):
    from core.adresse_site import signaler_reglages_absents
    for nom in ("MAIL_SERVER", "SMTP_HOST", "ADRESSE_SITE", "RENDER_EXTERNAL_URL"):
        monkeypatch.delenv(nom, raising=False)
    signaler_reglages_absents()
    assert "MAIL_SERVER" in caplog.text and "ADRESSE_SITE" in caplog.text
    caplog.clear()
    monkeypatch.setenv("MAIL_SERVER", "smtp.essai")
    monkeypatch.setenv("ADRESSE_SITE", SITE)
    signaler_reglages_absents()
    assert caplog.text == ""
