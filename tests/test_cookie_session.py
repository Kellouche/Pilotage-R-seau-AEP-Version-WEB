"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-17
Date de modification : 2026-12-17
Objet : Durée du cookie « Rester connecté » : 30 jours dans toutes les configurations, cohérente
        avec le libellé de la page de connexion, et effectivement posée à la connexion.
"""

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import pytest

from core.app_config import BaseConfig, DevConfig, ProdConfig, StagingConfig, TestConfig
from core.auth import create_user_with_org
from core.database import get_db_session, init_db
from hydropilot import create_app

DUREE_ATTENDUE = timedelta(days=30)


@pytest.mark.parametrize("config", [BaseConfig, DevConfig, TestConfig, StagingConfig, ProdConfig])
def test_duree_cookie_trente_jours_partout(config):
    assert config.REMEMBER_COOKIE_DURATION == DUREE_ATTENDUE


@pytest.fixture
def client_web(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'cookie_session.db'}")
    monkeypatch.setenv("FLASK_ENV", "testing")
    app = create_app("testing")
    app.config["WTF_CSRF_ENABLED"] = False
    init_db()
    with get_db_session() as session:
        create_user_with_org(session=session, email="cookie.test@regie-eaux.test",
                             password="CookieTest-2026!", full_name="Cookie test", org_name="Régie test")
    with app.test_client() as client:
        yield client


def test_libelle_de_connexion_annonce_trente_jours(client_web):
    html = client_web.get("/login").get_data(as_text=True)
    assert "Rester connecté pendant 30 jours" in html


def _cookie_memoire(reponse):
    return next((v for v in reponse.headers.getlist("Set-Cookie") if v.startswith("remember_token=")), None)


def test_cookie_pose_pour_trente_jours(client_web):
    reponse = client_web.post("/login", data={"email": "cookie.test@regie-eaux.test",
                                              "password": "CookieTest-2026!", "remember": "1"})
    assert reponse.status_code == 302
    cookie = _cookie_memoire(reponse)
    assert cookie is not None
    expiration = next(p.split("=", 1)[1] for p in cookie.split("; ") if p.lower().startswith("expires="))
    restant = parsedate_to_datetime(expiration) - datetime.now(timezone.utc)
    assert timedelta(days=29) < restant <= DUREE_ATTENDUE + timedelta(minutes=1)


def test_pas_de_cookie_sans_case_cochee(client_web):
    reponse = client_web.post("/login", data={"email": "cookie.test@regie-eaux.test",
                                              "password": "CookieTest-2026!"})
    assert reponse.status_code == 302
    assert _cookie_memoire(reponse) is None
