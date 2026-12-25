"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-22
Objet : Garde d'accès globale (core.garde_acces) : toute route non publique exige un acteur
        authentifié. Parcours complet de url_map sans connexion, liste publique exacte,
        route de projet servie sous /static refusée, requête fetch en JSON refusée en 401,
        utilisateur connecté et clé d'API admis, clé invalide refusée, réglage absent = protégé.
"""

import re

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import core.database
from core.auth import create_user_with_org, generate_api_key
from core.garde_acces import ENDPOINTS_PUBLICS
from core.models import ApiKey, Base, Organization
from hydropilot import create_app

LISTE_PUBLIQUE_ATTENDUE = frozenset({
    'static', 'misc.index', 'misc.pricing', 'misc.health', 'misc.ready', 'misc.favicon',
    'auth.login', 'auth.logout', 'auth.register', 'auth.verify_notice', 'auth.verify_email',
    'auth.resend_verification', 'auth.cancel_registration', 'auth.forgot_password',
    'auth.reset_password',
    'auth.confirmer_adresse',
})


@pytest.fixture
def app_test(monkeypatch, tmp_path):
    db_url = f"sqlite:///{tmp_path / 'garde_acces.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-garde-acces-123456")
    monkeypatch.setenv("FLASK_ENV", "testing")
    engine = create_engine(db_url, echo=False)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(core.database, "_engine", engine)
    monkeypatch.setattr(core.database, "_session_factory", session_factory)
    app = create_app("testing")
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    app.config["AUTH_REQUIRED"] = True
    return app, session_factory


def _url_pour_regle(regle):
    def remplacer(m):
        convertisseur = (m.group(1) or '').lower()
        if convertisseur == 'int':
            return '1'
        if convertisseur == 'float':
            return '1.0'
        return 'x'
    return re.sub(r'<(?:([a-zA-Z_]+):)?([a-zA-Z_]+)>', remplacer, regle.rule)


def test_liste_publique_exacte():
    assert ENDPOINTS_PUBLICS == LISTE_PUBLIQUE_ATTENDUE


def test_toutes_les_routes_non_publiques_refusees(app_test):
    app, _ = app_test
    client = app.test_client()
    for regle in app.url_map.iter_rules():
        url = _url_pour_regle(regle)
        for methode in sorted(regle.methods - {'OPTIONS'}):
            reponse = client.open(url, method=methode)
            if regle.endpoint in ENDPOINTS_PUBLICS:
                assert reponse.status_code != 401, (regle.endpoint, methode, url)
                if reponse.status_code == 302:
                    assert 'next=' not in (reponse.headers.get('Location') or ''), (regle.endpoint, methode, url)
            else:
                assert reponse.status_code in (401, 302), (regle.endpoint, methode, url, reponse.status_code)
                if reponse.status_code == 302:
                    assert (reponse.headers.get('Location') or '').startswith('/login?next='), (regle.endpoint, methode, url)


def test_route_de_projet_sous_static_refusee(app_test):
    app, _ = app_test
    reponse = app.test_client().get('/static/curves/x/y.png')
    assert reponse.status_code == 302
    assert (reponse.headers.get('Location') or '').startswith('/login?next=')


def test_fetch_json_refuse_en_401(app_test):
    app, _ = app_test
    reponse = app.test_client().get('/projects_list', headers={'Sec-Fetch-Mode': 'cors'})
    assert reponse.status_code == 401
    assert reponse.get_json()['error'] == 'Non authentifié.'


def test_utilisateur_connecte_admis(app_test):
    app, session_factory = app_test
    with session_factory() as session:
        create_user_with_org(session=session, email="garde@regie-eaux.test", password="MotDePasse123!", org_name="Régie Garde")
    client = app.test_client()
    client.post('/login', data={'email': 'garde@regie-eaux.test', 'password': 'MotDePasse123!'})
    assert client.get('/projects_list').status_code == 200


def test_cle_api_valide_admise_et_invalide_refusee(app_test):
    app, session_factory = app_test
    with session_factory() as session:
        create_user_with_org(session=session, email="cle@regie-eaux.test", password="MotDePasse123!", org_name="Régie Clé")
        org = session.execute(select(Organization)).scalars().first()
        full_key, prefix, key_hash = generate_api_key("hp_live")
        session.add(ApiKey(org_id=org.id, key_hash=key_hash, prefix=prefix, name="Test garde", scopes="read"))
        session.commit()

    client = app.test_client()
    valide = client.get('/projects_list', headers={'Authorization': f'Bearer {full_key}', 'Accept': 'application/json'})
    assert valide.status_code == 200
    invalide = client.get('/projects_list', headers={'Authorization': 'Bearer hp_live_invalide', 'Accept': 'application/json'})
    assert invalide.status_code == 401
    assert invalide.get_json()['error'] == 'Non authentifié.'

    # Sans Accept, la présence d'un en-tête Authorization suffit à attendre du JSON.
    sans_accept = client.get('/projects_list', headers={'Authorization': 'Bearer hp_live_invalide'})
    assert sans_accept.status_code == 401
    assert sans_accept.get_json()['error'] == 'Non authentifié.'


def test_reglage_absent_reste_protege(app_test):
    app, _ = app_test
    app.config.pop('AUTH_REQUIRED', None)
    try:
        reponse = app.test_client().get('/projects_list')
        assert reponse.status_code == 302
        assert (reponse.headers.get('Location') or '').startswith('/login?next=')
    finally:
        app.config['AUTH_REQUIRED'] = True
