"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Protections du compte et des pages : tentatives limitées, sessions fermées au changement de mot de passe, compte
        désactivé, lien d'activation jamais montré en production, écritures venues d'un autre site, en-têtes et cookies.
"""

import re
from datetime import date
from pathlib import Path

import pytest

import core.auth as auth
from core import limite_tentatives
from core.app_config import BaseConfig, ProdConfig
from core.auth import create_user_with_org
from core.database import get_db_session, init_db
from core.limite_tentatives import LimiteTentatives
from core.mailer import build_activation_email_content, generate_activation_token, send_activation_email
from core.models import Membership, User
from hydropilot import create_app

COURRIEL, MOT_DE_PASSE = "ingenieur@regie-eaux.test", "Essai-2026-solide!"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'protections.db'}")
    monkeypatch.setenv("FLASK_ENV", "testing")
    for limite in (limite_tentatives.CONNEXION_POSTE, limite_tentatives.CONNEXION_COMPTE, limite_tentatives.COURRIELS):
        limite.vider()
    application = create_app("testing")
    init_db()
    with get_db_session() as session:
        create_user_with_org(session=session, email=COURRIEL, password=MOT_DE_PASSE, full_name="Ingénieur", org_name="Régie test")
    yield application
    for limite in (limite_tentatives.CONNEXION_POSTE, limite_tentatives.CONNEXION_COMPTE, limite_tentatives.COURRIELS):
        limite.vider()


def _connecter(app, mot_de_passe=MOT_DE_PASSE, **options):
    client = app.test_client()
    reponse = client.post("/login", data={"email": COURRIEL, "password": mot_de_passe, **options})
    return client, reponse


def _modifier(**champs):
    with get_db_session() as session:
        user = session.query(User).filter_by(email=COURRIEL).one()
        for nom, valeur in champs.items():
            setattr(user, nom, valeur)


def test_fenetre_glissante():
    limite = LimiteTentatives(2, 60)
    limite.noter("a", 0)
    limite.noter("a", 30)
    assert limite.attente("a", 40) == 20 and limite.attente("b", 40) == 0
    assert limite.attente("a", 61) == 0   # la première tentative est sortie de la fenêtre


def test_connexion_bloquee_apres_dix_echecs(app):
    for _ in range(10):
        assert _connecter(app, "faux")[1].status_code == 401
    reponse = _connecter(app)[1]   # même le bon mot de passe attend
    assert reponse.status_code == 429 and 0 < int(reponse.headers["Retry-After"]) <= 900
    assert "Trop de tentatives" in reponse.get_data(as_text=True)


def test_changement_de_mot_de_passe(app):
    client, _ = _connecter(app)
    autre, _ = _connecter(app, remember="1")
    profil = {"full_name": "Ingénieur", "org_name": "Régie test", "email": COURRIEL, "password": "Nouveau-2026-solide!", "password_confirm": "Nouveau-2026-solide!"}
    refus = client.post("/profile", data=profil, follow_redirects=True).get_data(as_text=True)
    assert "mot de passe actuel" in refus and _connecter(app)[1].status_code == 302
    client.post("/profile", data={**profil, "current_password": MOT_DE_PASSE})
    assert client.get("/api/auth/me").status_code == 200        # session courante gardée
    assert autre.get("/api/auth/me").status_code == 401         # l'autre est fermée, cookie de 30 jours compris
    assert _connecter(app, "Nouveau-2026-solide!")[1].status_code == 302


def test_session_sans_empreinte_admise_un_temps(monkeypatch):
    class Jour(date):
        @classmethod
        def today(cls):
            return cls(2027, 2, 1)
    assert auth.session_valable(auth.empreinte_mot_de_passe("h"), "h") and not auth.session_valable("autre", "h")
    monkeypatch.setattr(auth, "date", Jour)
    assert not auth.session_valable("", "h")


def test_compte_desactive(app):
    client, _ = _connecter(app)
    _modifier(is_active=False)
    assert client.get("/api/auth/me").status_code == 401
    assert "désactivé" in _connecter(app)[1].get_data(as_text=True)
    # Un lien d'activation ne le réactive pas et n'ouvre pas de session.
    client.get("/verify-email", query_string={"token": generate_activation_token(COURRIEL, app.config["SECRET_KEY"])})
    client.post("/resend-verification", data={"email": COURRIEL})
    with get_db_session() as session:
        assert session.query(User).filter_by(email=COURRIEL).one().is_active is False


def test_lien_d_activation_jamais_montre_en_production(app):
    inscription = {"full_name": "Nouveau", "org_name": "Bureau d'études", "password": MOT_DE_PASSE, "password_confirm": MOT_DE_PASSE}
    client = app.test_client()
    assert "dev_token=" in client.post("/register", data={**inscription, "email": "a@bet.test"}).headers["Location"]
    app.config.update(ENVIRONMENT="production")
    reponse = client.post("/register", data={**inscription, "email": "b@bet.test"})
    assert "token" not in reponse.headers["Location"]
    page = client.get(reponse.headers["Location"] + "&dev_token=x").get_data(as_text=True)
    assert "verify-email?token" not in page and "pas pu être envoyé" in page
    with app.app_context():
        assert send_activation_email("b@bet.test", "", "https://x/lien") == (False, "non_configure")


def test_nom_saisi_sans_lien_ni_html_dans_le_courriel():
    texte, page = build_activation_email_content('<a href="//piege">Gagné</a>', "https://site/activer")
    assert '<a href="//piege">' not in page and "&lt;a href" in page
    texte, page = build_activation_email_content("Cliquez https://piege.example", "https://site/activer")
    assert "piege" not in texte + page and "Cher utilisateur" in texte


def test_lecteur_ne_renomme_pas_l_organisation(app):
    client, _ = _connecter(app)
    with get_db_session() as session:
        session.query(Membership).one().role = "viewer"
    page = client.post("/profile", data={"full_name": "X", "org_name": "Autre nom", "email": COURRIEL}, follow_redirects=True)
    assert "Seul un administrateur" in page.get_data(as_text=True)
    with get_db_session() as session:
        assert session.query(Membership).one().organization.name == "Régie test"


def test_cloture_du_compte_depuis_la_page(app):
    """Le formulaire envoie tout ce que le serveur exige."""
    client, _ = _connecter(app)
    formulaire = client.get("/profile").get_data(as_text=True).split('action="/profile/delete"', 1)[1].split("</form>", 1)[0]
    assert set(re.findall(r'name="(\w+)"', formulaire)) == {"password", "confirmation_text"}


def test_ecriture_depuis_un_autre_site_refusee(app):
    client, _ = _connecter(app)
    assert client.post("/profile", data={}, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.post("/profile", data={"email": COURRIEL}, headers={"Sec-Fetch-Site": "same-origin"}).status_code == 302
    assert client.get("/profile", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 200   # un lien reçu par courriel s'ouvre


def test_entetes_et_cookies(app):
    reponse = app.test_client().get("/login")
    assert reponse.headers["X-Content-Type-Options"] == "nosniff" and reponse.headers["X-Frame-Options"] == "SAMEORIGIN"
    politique = reponse.headers["Content-Security-Policy"]
    assert "script-src 'self';" in politique
    assert "http" not in politique and "*" not in politique and "connect-src 'self' data: blob:" in politique
    assert "frame-ancestors 'self'" in reponse.headers["Content-Security-Policy"] and "Strict-Transport-Security" not in reponse.headers
    cookies = [c for c in _connecter(app, remember="1")[1].headers.getlist("Set-Cookie") if c.startswith(("session=", "remember_token="))]
    assert len(cookies) == 2 and all("HttpOnly" in c and "SameSite=Lax" in c for c in cookies)
    assert ProdConfig.SESSION_COOKIE_SECURE is ProdConfig.REMEMBER_COOKIE_SECURE is True
    assert not getattr(BaseConfig, "SESSION_COOKIE_SECURE", False)
    app.config.update(ENVIRONMENT="production")
    assert "Strict-Transport-Security" in app.test_client().get("/login", base_url="https://localhost").headers


def test_pages_servies_sans_script_en_ligne_ni_fichier_d_un_tiers():
    """Les pages servies et tout ce qu'elles incluent ; les gabarits abandonnés ne comptent pas."""
    racine = Path(__file__).resolve().parents[1]
    sources = "".join(p.read_text(encoding="utf-8") for d in ("web_core", "hydropilot", "core") for p in (racine / d).rglob("*.py"))
    a_lire = set(re.findall(r"""render_template\(\s*['"]([\w/]+\.html)['"]""", sources))
    vues = set()
    while a_lire:
        nom = a_lire.pop()
        vues.add(nom)
        texte = (racine / "templates" / nom).read_text(encoding="utf-8")
        assert not re.findall(r"""<(?:script|link|iframe)[^>]+(?:src|href)=["'](?:https?:)?//[^"']+""", texte), nom
        assert not re.findall(r"""<script(?![^>]*(?:src=|application/json))[^>]*>|\son[a-z]+=["']|javascript:""", texte), nom
        a_lire |= set(re.findall(r"""{%-?\s*(?:include|extends|from|import)\s+['"]([\w/]+\.html)['"]""", texte)) - vues
    assert len(vues) > 20
    for script in (racine / "static" / "js").glob("hp-*.js"):
        assert not re.search(r"""\son[a-z]+=\\?["']|\beval\(|new Function\(""", script.read_text(encoding="utf-8")), script.name
    for feuille in (racine / "static" / "css" / "hp").glob("*.css"):
        assert not re.search(r"@import|url\(['\"]?(?:https?:)?//", feuille.read_text(encoding="utf-8")), feuille.name
