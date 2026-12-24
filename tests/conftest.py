"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-17
Date de modification : 2026-12-24
Objet : Configuration commune de la suite de tests : aucun envoi réel (email SMTP, WhatsApp
        Twilio) pendant les tests, quel que soit le contenu du fichier .env chargé par
        core/app_config.py. Les fonctions d'envoi passent alors dans leur mode « consigné »
        (core/mailer.py : statut « dev_logged » ; core/whatsapp_notifier.py : non configuré).
        Base de données propre à la session de tests : la base de développement n'est jamais écrite.
        « connecter » ouvre une vraie session : aucun test ne désactive l'authentification.
"""

import os
import shutil
import smtplib
import tempfile
from pathlib import Path

import pytest

import core.app_config  # noqa: F401 — lit le fichier .env une fois, avant que la base des tests soit posée

VARIABLES_ENVOI = (
    "MAIL_SERVER", "SMTP_HOST", "MAIL_USERNAME", "SMTP_USER", "MAIL_PASSWORD", "SMTP_PASSWORD",
    "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN",
)


def pytest_configure(config):
    """Base SQLite neuve pour toute la session, posée avant l'import des tests.

    app.py et les processus de calcul relisent le fichier .env et remettraient la base de développement :
    HYDROPILOT_ENV_CHARGE leur dit de garder l'environnement reçu.
    Un test qui veut sa propre base continue de la choisir.
    """
    config.dossier_base = Path(tempfile.mkdtemp(prefix="hydropilot_tests_"))
    config.base_avant = os.environ.get("DATABASE_URL")
    os.environ["HYDROPILOT_ENV_CHARGE"] = "1"
    os.environ["DATABASE_URL"] = f"sqlite:///{(config.dossier_base / 'tests.db').as_posix()}"
    # Tables et super-administrateur présents d'emblée, comme après un démarrage du serveur, quel que soit l'ordre des tests.
    from core.database import init_db, reset_db_engine
    init_db()
    reset_db_engine()


def pytest_unconfigure(config):
    from core.database import reset_db_engine
    reset_db_engine()
    os.environ.pop("HYDROPILOT_ENV_CHARGE", None)
    if config.base_avant is None:
        os.environ.pop("DATABASE_URL", None)
    else:
        os.environ["DATABASE_URL"] = config.base_avant
    shutil.rmtree(config.dossier_base, ignore_errors=True)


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


@pytest.fixture
def connecter(monkeypatch, tmp_path):
    """connecter(app) : client connecté à une organisation neuve, qui possède les projets du disque.

    Base et stockage des artefacts sont propres au test ; l'authentification reste active.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import core.database
    import core.project_manager_saas
    import core.results_manager_saas
    from core.auth import create_user_with_org
    from core.models import Base

    moteurs = []

    def _connecter(app, role="owner", formule="entreprise"):
        numero = len(moteurs)
        url = f"sqlite:///{(tmp_path / f'connexion_{numero}.db').as_posix()}"
        moteur = create_engine(url)
        moteurs.append(moteur)
        Base.metadata.create_all(moteur)
        fabrique = sessionmaker(bind=moteur, expire_on_commit=False)
        monkeypatch.setenv("DATABASE_URL", url)
        monkeypatch.setattr(core.database, "_engine", moteur)
        monkeypatch.setattr(core.database, "_session_factory", fabrique)
        monkeypatch.setenv("STORAGE_BACKEND", "local")
        monkeypatch.setenv("STORAGE_LOCAL_ROOT", str(tmp_path / "artefacts"))
        monkeypatch.setattr(core.project_manager_saas, "_project_manager_saas", None)
        monkeypatch.setattr(core.results_manager_saas, "_results_manager_saas", None)

        identifiants = {"email": f"essai{numero}@regie-eaux.dz", "password": "MotDePasseTest123!"}
        with fabrique() as session:
            _, org, _ = create_user_with_org(session=session, org_name=f"Essai {numero}", role=role, billing_plan=formule, **identifiants)
            slug = str(org.slug)
        for cle, valeur in (("TESTING", True), ("WTF_CSRF_ENABLED", False), ("AUTH_REQUIRED", True), ("ORG_PROJETS_LOCAUX", slug)):
            monkeypatch.setitem(app.config, cle, valeur)
        client = app.test_client()
        reponse = client.post("/login", data=identifiants)
        assert reponse.status_code == 302, "connexion de test refusée"
        return client

    yield _connecter
    for moteur in moteurs:
        moteur.dispose()
