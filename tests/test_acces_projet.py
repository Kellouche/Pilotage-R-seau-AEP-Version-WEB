"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-22
Objet : Cloisonnement des projets par organisation (serveur) : décision d'accès, garde globale
        sur tous les project_id et job_id de la requête, atelier, import et clé d'API.
        Base SQLite et dossier projects/ temporaires ; aucun calcul EPANET réel n'est lancé.
"""

import hashlib
import io
import shutil
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import core.database
from core.auth import create_user_with_org, generate_api_key
from core.jobs import create_job
from core.models import ApiKey, Base, Job, Organization, Project
from hydropilot import create_app

RACINE = Path(__file__).resolve().parents[1]
MDP = "MotDePasseTest123!"
MINI_INP = """[TITLE]
 mini
[JUNCTIONS]
 J1 100 5
[RESERVOIRS]
 R1 150
[PIPES]
 P1 R1 J1 1000 100 100 0 Open
[OPTIONS]
 Units LPS
 Headloss H-W
[TIMES]
 Duration 24:00
[END]
"""


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'projects').mkdir()
    (tmp_path / 'uploads').mkdir()
    db_url = f"sqlite:///{tmp_path / 'acces.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SECRET_KEY", "test-secret-acces-projet-123456")
    monkeypatch.setenv("FLASK_ENV", "testing")
    engine = create_engine(db_url, echo=False)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(core.database, "_engine", engine)
    monkeypatch.setattr(core.database, "_session_factory", session_factory)
    app = create_app("testing")
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, AUTH_REQUIRED=True)
    return app, session_factory, tmp_path


def _utilisateur(session_factory, email, org_name, role='owner'):
    with session_factory() as session:
        user, org, _ = create_user_with_org(session=session, email=email, password=MDP, org_name=org_name, role=role)
        return str(user.id), str(org.id), str(org.slug)


def _membre(session_factory, org_id, email, role):
    from core.auth import hash_password
    from core.models import Membership, User
    with session_factory() as session:
        user = User(email=email, password_hash=hash_password(MDP), full_name=email, is_active=True, email_verified=True)
        session.add(user)
        session.flush()
        session.add(Membership(org_id=org_id, user_id=user.id, role=role))
        session.commit()
        return str(user.id)


def _projet(session_factory, org_id, slug, dossier=True):
    with session_factory() as session:
        session.add(Project(id=slug, slug=slug, name=slug, org_id=org_id, nodes_count=1, pipes_count=1))
        session.commit()
    if dossier:
        data = Path('projects') / slug / 'data'
        data.mkdir(parents=True, exist_ok=True)
        (data / 'mini.inp').write_text(MINI_INP, encoding='utf-8')


def _connecter(client, email):
    return client.post('/login', data={'email': email, 'password': MDP})


def _url(regle, project_id):
    import re

    def remplacer(m):
        conv, arg = (m.group(1) or '').lower(), m.group(2)
        if arg == 'project_id':
            return project_id
        return '1' if conv == 'int' else 'x'
    return re.sub(r'<(?:([a-zA-Z_]+):)?([a-zA-Z_]+)>', remplacer, regle.rule)


def _reponse(reponse):
    return reponse.status_code, reponse.get_data()


def test_toutes_les_routes_project_id_cloisonnees(env):
    app, session_factory, _ = env
    _, org_a, _ = _utilisateur(session_factory, "a@regie.test", "Régie A")
    _utilisateur(session_factory, "b@regie.test", "Régie B")
    _projet(session_factory, org_a, 'projet-a')
    client = app.test_client()
    _connecter(client, "b@regie.test")

    parcourues = 0
    for regle in app.url_map.iter_rules():
        if 'project_id' not in regle.arguments:
            continue
        for methode in sorted(regle.methods - {'OPTIONS'}):
            avec_a = client.open(_url(regle, 'projet-a'), method=methode)
            avec_x = client.open(_url(regle, 'projet-inexistant'), method=methode)
            assert _reponse(avec_a) == _reponse(avec_x), (regle.endpoint, methode)
            assert avec_a.status_code == 404, (regle.endpoint, methode, avec_a.status_code)
            parcourues += 1
    assert parcourues > 20


def test_project_id_dans_json_formulaire_ou_parametres(env):
    app, session_factory, _ = env
    _, org_a, _ = _utilisateur(session_factory, "a@regie.test", "Régie A")
    _utilisateur(session_factory, "b@regie.test", "Régie B")
    _projet(session_factory, org_a, 'projet-a')
    client = app.test_client()
    _connecter(client, "b@regie.test")

    cas = [
        ('/run_simulation', 'post', {'json': {'project_id': None}}),
        ('/run_auto_workflow', 'post', {'json': {'project_id': None}}),
        ('/run_auto_workflow_continue', 'post', {'json': {'project_id': None}}),
        ('/run_web_simulation', 'post', {'json': {'project_id': None}}),
        ('/apply_variant', 'post', {'json': {'project_id': None}}),
        ('/extract_simulation_document', 'post', {'data': {'project_id': None}}),
        ('/get_simulation_profiles', 'get', {'query_string': {'project_id': None}}),
    ]
    for url, methode, options in cas:
        def envoyer(project_id):
            opts = dict(options)
            if 'json' in opts:
                opts['json'] = {'project_id': project_id}
            elif 'data' in opts:
                opts['data'] = {'project_id': project_id}
            else:
                opts['query_string'] = {'project_id': project_id}
            return getattr(client, methode)(url, **opts)
        avec_a, avec_x = envoyer('projet-a'), envoyer('projet-inexistant')
        assert _reponse(avec_a) == _reponse(avec_x), url
        assert avec_a.status_code == 404, (url, avec_a.status_code)


def test_adresse_projet_b_corps_projet_a_refuse(env):
    app, session_factory, _ = env
    _, org_a, _ = _utilisateur(session_factory, "a@regie.test", "Régie A")
    _, org_b, _ = _utilisateur(session_factory, "b@regie.test", "Régie B")
    _projet(session_factory, org_a, 'projet-a')
    _projet(session_factory, org_b, 'projet-b')
    client = app.test_client()
    _connecter(client, "b@regie.test")
    reponse = client.post('/save_daily_inputs/projet-b', json={'project_id': 'projet-a'})
    assert reponse.status_code == 404


def test_projet_sur_disque_seulement(env):
    app, session_factory, _ = env
    _, _, slug_a = _utilisateur(session_factory, "a@regie.test", "Régie A")
    _utilisateur(session_factory, "b@regie.test", "Régie B")
    data = Path('projects') / 'local-x' / 'data'
    data.mkdir(parents=True)
    (data / 'mini.inp').write_text(MINI_INP, encoding='utf-8')

    client = app.test_client()
    _connecter(client, "a@regie.test")
    app.config['ORG_PROJETS_LOCAUX'] = ''
    assert client.get('/simulation/local-x').status_code == 404
    app.config['ORG_PROJETS_LOCAUX'] = slug_a
    assert client.get('/simulation/local-x').status_code == 200
    assert client.get('/simulation/LOCAL-X').status_code == 404
    assert client.get('/simulation/local-x.').status_code == 404
    from core.acces_projet import decision_acces_projet
    with session_factory() as session:
        org = session.execute(select(Organization).where(Organization.slug == slug_a)).scalar_one()
        assert decision_acces_projet('../local-x', org) is None

    app.test_client().post('/logout')
    client_b = app.test_client()
    _connecter(client_b, "b@regie.test")
    assert client_b.get('/simulation/local-x').status_code == 404


def _empreinte(dossier):
    h = hashlib.sha256()
    for fichier in sorted(Path(dossier).rglob('*')):
        if fichier.is_file():
            h.update(str(fichier.relative_to(dossier)).encode('utf-8'))
            h.update(fichier.read_bytes())
    return h.hexdigest()


def test_demonstration_lecture_seule(env):
    app, session_factory, tmp_path = env
    _, org_a, _ = _utilisateur(session_factory, "a@regie.test", "Régie A", role='owner')
    _utilisateur(session_factory, "b@regie.test", "Régie B")
    source = RACINE / 'projects' / 'SC2026-Base'
    if not source.is_dir():
        pytest.skip('SC2026-Base absent')
    shutil.copytree(source, tmp_path / 'projects' / 'SC2026-Base', dirs_exist_ok=True)
    demo = tmp_path / 'projects' / 'SC2026-Base'
    avant = _empreinte(demo)

    client = app.test_client()
    _connecter(client, "a@regie.test")
    for regle in app.url_map.iter_rules():
        if 'project_id' not in regle.arguments or 'GET' not in regle.methods:
            continue
        client.get(_url(regle, 'SC2026-Base'))

    refus = client.post('/run_simulation', json={'project_id': 'SC2026-Base'})
    assert refus.status_code == 403
    assert refus.get_json()['error'] == 'Projet de démonstration en lecture seule.'
    suppression = client.delete('/delete_project/SC2026-Base')
    assert suppression.status_code == 403

    assert _empreinte(demo) == avant
    client_b = app.test_client()
    _connecter(client_b, "b@regie.test")
    assert client_b.get('/simulation/SC2026-Base').status_code == 200


def test_roles_lecture_et_ecriture(env):
    app, session_factory, _ = env
    owner_id, org_a, _ = _utilisateur(session_factory, "owner@regie.test", "Régie A", role='owner')
    _membre(session_factory, org_a, "viewer@regie.test", 'viewer')
    _membre(session_factory, org_a, "engineer@regie.test", 'engineer')
    _projet(session_factory, org_a, 'projet-a')

    client = app.test_client()
    _connecter(client, "viewer@regie.test")
    assert client.get('/simulation/projet-a').status_code == 200
    assert client.post('/save_daily_inputs/projet-a', json={}).status_code == 403

    client = app.test_client()
    _connecter(client, "engineer@regie.test")
    reponse = client.post('/save_daily_inputs/projet-a', json={})
    assert reponse.status_code != 403


def test_jobs_cloisonnes(env):
    app, session_factory, _ = env
    _, org_a, _ = _utilisateur(session_factory, "a@regie.test", "Régie A")
    _utilisateur(session_factory, "b@regie.test", "Régie B")
    _projet(session_factory, org_a, 'projet-a')
    with session_factory() as session:
        job = create_job(session=session, org_id=org_a, project_id='projet-a', job_type='simulation', payload={})
        job_id = str(job.id)
        statut_initial = job.status

    client = app.test_client()
    _connecter(client, "b@regie.test")
    assert client.get(f'/api/jobs/{job_id}').status_code == 404
    assert client.post(f'/api/jobs/{job_id}/cancel', json={'reason': 'test'}).status_code == 404

    with session_factory() as session:
        assert session.get(Job, job_id).status == statut_initial


def test_import_sous_un_dossier_existant(env):
    app, session_factory, tmp_path = env
    _, org_a, _ = _utilisateur(session_factory, "a@regie.test", "Régie A")
    _, org_b, _ = _utilisateur(session_factory, "b@regie.test", "Régie B")
    _projet(session_factory, org_b, 'collision')
    marqueur = Path('projects') / 'collision' / 'marqueur.txt'
    marqueur.write_text('intact', encoding='utf-8')

    client = app.test_client()
    _connecter(client, "a@regie.test")
    reponse = client.post('/upload', data={
        'project_name': 'collision',
        'file': (io.BytesIO(MINI_INP.encode('utf-8')), 'collision.inp'),
    }, content_type='multipart/form-data')
    assert reponse.status_code == 200
    nouvel_id = reponse.get_json()['project_id']
    assert nouvel_id != 'collision' and nouvel_id.startswith('collision-')
    assert marqueur.read_text(encoding='utf-8') == 'intact'

    with session_factory() as session:
        session.add(Project(id='deja-a', slug='deja-a', name='deja-a', org_id=org_a, nodes_count=0, pipes_count=0))
        session.commit()
    conflit = client.post('/upload', data={
        'project_name': 'deja-a',
        'file': (io.BytesIO(MINI_INP.encode('utf-8')), 'deja-a.inp'),
    }, content_type='multipart/form-data')
    assert conflit.status_code == 409


def test_cle_api_autre_organisation(env):
    app, session_factory, _ = env
    _, org_a, _ = _utilisateur(session_factory, "a@regie.test", "Régie A")
    _, org_b, _ = _utilisateur(session_factory, "b@regie.test", "Régie B")
    _projet(session_factory, org_a, 'projet-a')
    with session_factory() as session:
        full_key, prefix, key_hash = generate_api_key('hp_live')
        session.add(ApiKey(org_id=org_b, key_hash=key_hash, prefix=prefix, name='Clé B', scopes='read'))
        session.commit()
    client = app.test_client()
    reponse = client.get('/simulation/projet-a', headers={'Authorization': f'Bearer {full_key}', 'Accept': 'application/json'})
    assert reponse.status_code == 404


def test_identifiant_json_non_textuel_refuse(env):
    """5a. Toute valeur JSON non textuelle (hors null et "") donne 404 sans modifier le projet."""
    app, session_factory, tmp_path = env
    _, org_a, _ = _utilisateur(session_factory, "a@regie.test", "Régie A")
    _utilisateur(session_factory, "b@regie.test", "Régie B")
    _projet(session_factory, org_a, '123')
    dossier = tmp_path / 'projects' / '123'
    (dossier / 'results_core.json').write_text('{"status": "intact"}', encoding='utf-8')
    avant = _empreinte(dossier)

    client = app.test_client()
    _connecter(client, "b@regie.test")
    routes = [
        '/apply_variant',
        '/run_simulation',
        '/run_auto_workflow',
        '/run_auto_workflow_continue',
        '/run_web_simulation',
    ]
    valeurs = [123, 123.0, 0, True, ['123'], {'a': 1}]
    for route in routes:
        for valeur in valeurs:
            reponse = client.post(route, json={'project_id': valeur})
            assert reponse.status_code == 404, (route, valeur, reponse.status_code)
    assert _empreinte(dossier) == avant


def test_import_sans_organisation_refuse(env):
    """5b. Utilisateur connecté sans organisation : /upload rend 403 sans créer de projet ni de dossier."""
    from core.auth import hash_password
    from core.models import User

    app, session_factory, tmp_path = env
    _utilisateur(session_factory, "a@regie.test", "Régie A")
    with session_factory() as session:
        session.add(User(
            email="sansorg@regie.test",
            password_hash=hash_password(MDP),
            full_name="Sans Organisation",
            is_active=True,
            email_verified=True,
        ))
        session.commit()

    client = app.test_client()
    _connecter(client, "sansorg@regie.test")
    reponse = client.post('/upload', data={
        'project_name': 'orphelin',
        'file': (io.BytesIO(MINI_INP.encode('utf-8')), 'orphelin.inp'),
    }, content_type='multipart/form-data')
    assert reponse.status_code == 403
    assert reponse.get_json() == {'error': 'Aucune organisation active : import impossible.'}
    with session_factory() as session:
        assert session.execute(select(Project)).scalars().all() == []
    assert list((tmp_path / 'projects').iterdir()) == []
    assert list((tmp_path / 'uploads').iterdir()) == []


def test_methodes_ecriture_refusees_demo_et_viewer(env):
    """5c. Toutes les méthodes hors GET/HEAD/OPTIONS rendent 403 sur démo et pour un viewer."""
    from core.garde_acces import ENDPOINTS_POST_LECTURE

    app, session_factory, tmp_path = env
    _, org_a, _ = _utilisateur(session_factory, "owner@regie.test", "Régie A", role='owner')
    _membre(session_factory, org_a, "viewer@regie.test", 'viewer')
    _projet(session_factory, org_a, 'projet-a')

    source = RACINE / 'projects' / 'SC2026-Base'
    if not source.is_dir():
        pytest.skip('SC2026-Base absent')
    shutil.copytree(source, tmp_path / 'projects' / 'SC2026-Base', dirs_exist_ok=True)

    # Parcours sur la démonstration (en tant que owner)
    client_owner = app.test_client()
    _connecter(client_owner, "owner@regie.test")
    parcourues_demo = 0
    for regle in app.url_map.iter_rules():
        if 'project_id' not in regle.arguments or regle.endpoint in ENDPOINTS_POST_LECTURE:
            continue
        for methode in sorted(regle.methods - {'GET', 'HEAD', 'OPTIONS'}):
            reponse = client_owner.open(_url(regle, 'SC2026-Base'), method=methode)
            assert reponse.status_code == 403, ('demo', regle.endpoint, methode, reponse.status_code)
            parcourues_demo += 1
    assert parcourues_demo > 0

    # Parcours sur le projet de l'organisation (en tant que viewer)
    client_viewer = app.test_client()
    _connecter(client_viewer, "viewer@regie.test")
    parcourues_viewer = 0
    for regle in app.url_map.iter_rules():
        if 'project_id' not in regle.arguments or regle.endpoint in ENDPOINTS_POST_LECTURE:
            continue
        for methode in sorted(regle.methods - {'GET', 'HEAD', 'OPTIONS'}):
            reponse = client_viewer.open(_url(regle, 'projet-a'), method=methode)
            assert reponse.status_code == 403, ('viewer', regle.endpoint, methode, reponse.status_code)
            parcourues_viewer += 1
    assert parcourues_viewer > 0


def test_viewer_run_simulation_json_refuse(env):
    """5d. Un viewer ne peut pas lancer /run_simulation sur le projet de son organisation."""
    app, session_factory, _ = env
    _, org_a, _ = _utilisateur(session_factory, "owner@regie.test", "Régie A", role='owner')
    _membre(session_factory, org_a, "viewer@regie.test", 'viewer')
    _projet(session_factory, org_a, 'projet-a')

    client = app.test_client()
    _connecter(client, "viewer@regie.test")
    reponse = client.post('/run_simulation', json={'project_id': 'projet-a'})
    assert reponse.status_code == 403


def test_import_collision_casse_base_sans_dossier(env):
    """5e. « PROJET-A » importé par B quand « projet-a » appartient à A en base (sans dossier) : suffixé."""
    app, session_factory, _ = env
    _, org_a, _ = _utilisateur(session_factory, "a@regie.test", "Régie A")
    _utilisateur(session_factory, "b@regie.test", "Régie B")
    _projet(session_factory, org_a, 'projet-a', dossier=False)

    client = app.test_client()
    _connecter(client, "b@regie.test")
    reponse = client.post('/upload', data={
        'project_name': 'PROJET-A',
        'file': (io.BytesIO(MINI_INP.encode('utf-8')), 'PROJET-A.inp'),
    }, content_type='multipart/form-data')
    assert reponse.status_code == 200
    nouvel_id = reponse.get_json()['project_id']
    assert nouvel_id != 'PROJET-A'
    assert nouvel_id.startswith('PROJET-A-')
