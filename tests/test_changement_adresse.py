"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Changement de l'adresse de connexion : l'ancienne reste valable jusqu'à la confirmation, le lien ne sert qu'une fois.
"""

import html
import re

import pytest

from core import changement_adresse, limite_tentatives
from core.auth import create_user_with_org
from core.database import get_db_session, init_db
from core.models import User
from hydropilot import create_app

ANCIENNE, NOUVELLE, MOT_DE_PASSE = "ancien@regie-eaux.test", "nouveau@regie-eaux.test", "Essai-2026-solide!"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'adresse.db'}")
    monkeypatch.setenv("FLASK_ENV", "testing")
    limites = (limite_tentatives.CONNEXION_POSTE, limite_tentatives.CONNEXION_COMPTE, limite_tentatives.COURRIELS)
    [limite.vider() for limite in limites]
    application = create_app("testing")
    init_db()
    with get_db_session() as session:
        create_user_with_org(session=session, email=ANCIENNE, password=MOT_DE_PASSE, full_name="Ingénieur", org_name="Régie test")
    yield application
    [limite.vider() for limite in limites]


@pytest.fixture
def envois(monkeypatch):
    recus = []
    monkeypatch.setattr(changement_adresse, "_envoyer_email", lambda a, sujet, texte, *_: recus.append((a, texte)) or (True, "sent"))
    return recus


def _connecter(app, adresse=ANCIENNE, mot_de_passe=MOT_DE_PASSE):
    client = app.test_client()
    return client, client.post("/login", data={"email": adresse, "password": mot_de_passe}).status_code


def _demander(client, **champs):
    donnees = {"full_name": "Ingénieur", "org_name": "Régie test", "email": NOUVELLE, "current_password": MOT_DE_PASSE, **champs}
    page = client.post("/profile", data=donnees, follow_redirects=True)
    return html.unescape(page.get_data(as_text=True))


def _lien(envois):
    return re.search(r"/profile/confirmer-adresse/\S+", envois[-1][1]).group(0)


def test_ancienne_adresse_valable_jusqu_a_la_confirmation(app, envois):
    client, _ = _connecter(app)
    assert f"envoyé à {NOUVELLE}" in _demander(client)
    assert [a for a, _ in envois] == [NOUVELLE]
    assert _connecter(app)[1] == 302 and _connecter(app, NOUVELLE)[1] == 401

    lien = _lien(envois)
    messagerie = app.test_client()   # une messagerie qui ouvre le lien d'elle-même ne change rien
    assert NOUVELLE in messagerie.get(lien).get_data(as_text=True)
    assert _connecter(app)[1] == 302

    assert messagerie.post(lien).status_code == 302
    assert _connecter(app, NOUVELLE)[1] == 302 and _connecter(app)[1] == 401
    assert envois[-1][0] == ANCIENNE and NOUVELLE in envois[-1][1]
    assert client.get("/profile").status_code == 200   # la session ouverte reste ouverte
    assert "déjà utilisé" in html.unescape(messagerie.get(lien, follow_redirects=True).get_data(as_text=True))


def test_lien_sans_effet_apres_changement_de_mot_de_passe(app, envois):
    client, _ = _connecter(app)
    _demander(client)
    lien = _lien(envois)
    client.post("/profile", data={"email": ANCIENNE, "current_password": MOT_DE_PASSE, "password": "Autre-2026-solide!",
                                  "password_confirm": "Autre-2026-solide!"})
    app.test_client().post(lien)
    assert _connecter(app, ANCIENNE, "Autre-2026-solide!")[1] == 302


def test_adresse_prise_entre_temps(app, envois):
    client, _ = _connecter(app)
    _demander(client)
    with get_db_session() as session:
        create_user_with_org(session=session, email=NOUVELLE, password=MOT_DE_PASSE, full_name="Autre", org_name="Autre régie")
    page = app.test_client().post(_lien(envois), follow_redirects=True).get_data(as_text=True)
    assert "autre compte" in page and _connecter(app)[1] == 302


def test_mot_de_passe_actuel_et_envoi_obligatoires(app, envois, monkeypatch):
    client, _ = _connecter(app)
    assert "mot de passe actuel" in _demander(client, current_password="") and envois == []
    monkeypatch.setattr(changement_adresse, "_envoyer_email", lambda *_: (False, "non_configure"))
    assert "n'a pas changé" in _demander(client)
    with get_db_session() as session:
        assert session.query(User).filter_by(email=ANCIENNE).count() == 1


def test_jeton_modifie_refuse(app):
    page = app.test_client().get("/profile/confirmer-adresse/faux.jeton", follow_redirects=True).get_data(as_text=True)
    assert "invalide" in page


def test_nom_piege_dans_le_message(monkeypatch):
    pages = []
    monkeypatch.setattr(changement_adresse, "_envoyer_email", lambda _a, _s, _t, page, *_: pages.append(page) or (True, "sent"))
    changement_adresse.prevenir_ancienne('<a href="//x">Gagné</a>', ANCIENNE, "<b>x</b>@regie.test")
    changement_adresse.envoyer_confirmation("<b>Nom</b>", NOUVELLE, "https://site/lien")
    assert all("<b>" not in page and '<a href="//x' not in page for page in pages) and len(pages) == 2
