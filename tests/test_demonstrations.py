"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-22
Objet : Tests de la page « Projets » : réseaux de démonstration (liste, badges,
        absence de suppression, absence de demo-model), projets locaux filtrés
        par ORG_PROJETS_LOCAUX, tolérance aux results_core.json illisibles et
        copie POST /projets/<id>/copier (quotas, rôles, isolation, empreinte).
        Base SQLite et dossier projects/ temporaires ; aucun calcul EPANET réel.
"""

import hashlib
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import core.database
from core.auth import create_user_with_org, hash_password
from core.models import Base, Membership, Project, User
from hydropilot import create_app

MDP = "MotDePasseTest123!"
MINI_INP = """[TITLE]
 Réseau de démonstration minimal
[JUNCTIONS]
 J1 100 5
 J2 95 4
[RESERVOIRS]
 R1 150
[PIPES]
 P1 R1 J1 1000 100 100 0 Open
 P2 J1 J2 500 80 100 0 Open
[OPTIONS]
 Units LPS
 Headloss H-W
[TIMES]
 Duration 24:00
[COORDINATES]
 R1 0 0
 J1 100 0
 J2 200 0
[END]
"""


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'projects').mkdir()
    (tmp_path / 'uploads').mkdir()
    db_url = f"sqlite:///{tmp_path / 'demos.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SECRET_KEY", "test-secret-demonstrations-123456")
    monkeypatch.setenv("FLASK_ENV", "testing")
    engine = create_engine(db_url, echo=False)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(core.database, "_engine", engine)
    monkeypatch.setattr(core.database, "_session_factory", session_factory)
    app = create_app("testing")
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, AUTH_REQUIRED=True)
    return app, session_factory, tmp_path


def _utilisateur(session_factory, email, org_name, role='owner', plan='bet'):
    with session_factory() as session:
        user, org, _ = create_user_with_org(
            session=session, email=email, password=MDP, org_name=org_name, role=role, billing_plan=plan,
        )
        return str(user.id), str(org.id), str(org.slug)


def _membre(session_factory, org_id, email, role):
    with session_factory() as session:
        user = User(email=email, password_hash=hash_password(MDP), full_name=email, is_active=True, email_verified=True)
        session.add(user)
        session.flush()
        session.add(Membership(org_id=org_id, user_id=user.id, role=role))
        session.commit()
        return str(user.id)


def _connecter(client, email):
    return client.post('/login', data={'email': email, 'password': MDP})


def _creer_demo(tmp_path: Path, demo_id: str = 'SC2026-Base', fichier: str = 'SC2026-Base.inp') -> Path:
    dossier = tmp_path / 'projects' / demo_id
    (dossier / 'data').mkdir(parents=True, exist_ok=True)
    (dossier / 'data' / fichier).write_text(MINI_INP, encoding='utf-8')
    (dossier / 'results_core.json').write_text(
        '{"summary": {"overall_status": "OK"}, "project_info": {"timestamp": "2026-12-20 10:00:00"}}',
        encoding='utf-8',
    )
    (dossier / 'outputs').mkdir(exist_ok=True)
    (dossier / 'outputs' / 'rapport.txt').write_text('sortie demo', encoding='utf-8')
    return dossier


def _empreinte(dossier: Path) -> str:
    h = hashlib.sha256()
    for fichier in sorted(dossier.rglob('*')):
        if fichier.is_file():
            h.update(str(fichier.relative_to(dossier)).encode('utf-8'))
            h.update(fichier.read_bytes())
    return h.hexdigest()


def test_a_et_b_liste_demonstrations_et_org_sans_projet(env):
    """a & b. A et B voient la démo avec badge, sans data-supprimer ni data-projet, même sans projet."""
    app, session_factory, tmp_path = env
    _utilisateur(session_factory, "a@regie.test", "Régie A")
    _utilisateur(session_factory, "b@regie.test", "Régie B")
    _creer_demo(tmp_path)

    for email in ("a@regie.test", "b@regie.test"):
        client = app.test_client()
        _connecter(client, email)
        page = client.get('/projects')
        assert page.status_code == 200
        html = page.get_data(as_text=True)
        assert 'Réseaux de démonstration' in html
        assert 'Démonstration' in html
        assert 'Réseau SC2026' in html
        assert 'Bienvenue dans votre espace de travail' in html
        assert 'data-supprimer="SC2026-Base"' not in html
        assert 'data-projet="SC2026-Base"' not in html

        api = client.get('/projects_list')
        assert api.status_code == 200
        donnees = api.get_json()
        assert donnees['projects'] == []
        assert [d['id'] for d in donnees['demonstrations']] == ['SC2026-Base']


def test_c_et_d_copie_modele_seul_isolation_et_double_copie(env):
    """c & d. Copie 201 : modèle seul identique octet pour octet, demo intacte, isolation B=404, 2 copies distinctes."""
    app, session_factory, tmp_path = env
    _utilisateur(session_factory, "a@regie.test", "Régie A")
    _utilisateur(session_factory, "b@regie.test", "Régie B")
    demo = _creer_demo(tmp_path)
    avant = _empreinte(demo)
    octets_modele = (demo / 'data' / 'SC2026-Base.inp').read_bytes()

    client_a = app.test_client()
    _connecter(client_a, "a@regie.test")
    rep1 = client_a.post('/projets/SC2026-Base/copier')
    assert rep1.status_code == 201
    d1 = rep1.get_json()
    assert d1['success'] is True
    assert d1['project_name'] == 'Réseau SC2026 — copie'
    id1 = d1['project_id']

    copie_dir = tmp_path / 'projects' / id1
    assert sorted(p.name for p in (copie_dir / 'data').iterdir()) == ['SC2026-Base.inp']
    assert (copie_dir / 'data' / 'SC2026-Base.inp').read_bytes() == octets_modele
    assert not (copie_dir / 'results_core.json').exists()
    assert not (copie_dir / 'outputs' / 'rapport.txt').exists()
    assert not (copie_dir / 'reports').exists() or not any((copie_dir / 'reports').rglob('*'))
    assert _empreinte(demo) == avant

    # Visible pour A, 404 pour B
    assert client_a.get(f'/simulation/{id1}').status_code == 200
    client_b = app.test_client()
    _connecter(client_b, "b@regie.test")
    assert client_b.get(f'/simulation/{id1}').status_code == 404

    # Seconde copie : identifiant et nom différents
    rep2 = client_a.post('/projets/SC2026-Base/copier')
    assert rep2.status_code == 201
    d2 = rep2.get_json()
    assert d2['project_id'] != id1
    assert d2['project_name'] == 'Réseau SC2026 — copie 2'


def test_e_copie_permissions_et_cibles_invalides(env):
    """e. Viewer 403, sans organisation 403, projet ordinaire 404, projet inexistant 404."""
    app, session_factory, tmp_path = env
    _, org_a, _ = _utilisateur(session_factory, "owner@regie.test", "Régie A", role='owner')
    _membre(session_factory, org_a, "viewer@regie.test", 'viewer')
    _creer_demo(tmp_path)

    with session_factory() as session:
        session.add(Project(id='projet-a', slug='projet-a', name='Projet A', org_id=org_a, nodes_count=1, pipes_count=1))
        session.add(User(
            email="sansorg@regie.test", password_hash=hash_password(MDP),
            full_name="Sans Org", is_active=True, email_verified=True,
        ))
        session.commit()

    client_viewer = app.test_client()
    _connecter(client_viewer, "viewer@regie.test")
    assert client_viewer.post('/projets/SC2026-Base/copier').status_code == 403
    assert 'data-copier=' not in client_viewer.get('/projects').get_data(as_text=True)

    client_sansorg = app.test_client()
    _connecter(client_sansorg, "sansorg@regie.test")
    assert client_sansorg.post('/projets/SC2026-Base/copier').status_code == 403

    client_owner = app.test_client()
    _connecter(client_owner, "owner@regie.test")
    assert client_owner.post('/projets/projet-a/copier').status_code == 404
    assert client_owner.post('/projets/inexistant/copier').status_code == 404


def test_f_copie_quotas_projets_et_taille(env, monkeypatch):
    """f. Quota de projets atteint puis réseau trop grand : refus sans rien créer."""
    import core.creation_projet as cp

    app, session_factory, tmp_path = env
    _, org_a, _ = _utilisateur(session_factory, "a@regie.test", "Régie A", plan='education')
    _creer_demo(tmp_path)

    # Remplir le quota de 3 projets (plan education)
    with session_factory() as session:
        for i in range(3):
            session.add(Project(id=f'p-{i}', slug=f'p-{i}', name=f'P{i}', org_id=org_a, nodes_count=1, pipes_count=1))
        session.commit()

    client = app.test_client()
    _connecter(client, "a@regie.test")
    rep_proj = client.post('/projets/SC2026-Base/copier')
    assert rep_proj.status_code == 403
    assert rep_proj.get_json().get('quota_exceeded') == 'max_projects'
    with session_factory() as session:
        assert len(session.execute(select(Project).where(Project.org_id == org_a)).scalars().all()) == 3

    # Quota de taille du réseau (simuler un modèle > 150 nœuds)
    monkeypatch.setattr(cp, 'check_network_size_quota', lambda org, n: (False, 'Réseau trop grand.'))
    rep_taille = client.post('/projets/SC2026-Base/copier')
    assert rep_taille.status_code == 403
    assert rep_taille.get_json().get('quota_exceeded') == 'network_size'
    assert sorted(p.name for p in (tmp_path / 'projects').iterdir()) == ['SC2026-Base']


def test_g_projet_local_filtre_par_org_projets_locaux(env):
    """g. Projet local visible seulement pour ORG_PROJETS_LOCAUX."""
    app, session_factory, tmp_path = env
    _, _, slug_a = _utilisateur(session_factory, "a@regie.test", "Régie A")
    _utilisateur(session_factory, "b@regie.test", "Régie B")
    local_dir = tmp_path / 'projects' / 'local-demo'
    (local_dir / 'data').mkdir(parents=True)
    (local_dir / 'data' / 'local.inp').write_text(MINI_INP, encoding='utf-8')

    client_a = app.test_client()
    _connecter(client_a, "a@regie.test")
    app.config['ORG_PROJETS_LOCAUX'] = ''
    assert client_a.get('/projects_list').get_json()['projects'] == []

    app.config['ORG_PROJETS_LOCAUX'] = slug_a
    projets_a = client_a.get('/projects_list').get_json()['projects']
    assert len(projets_a) == 1
    assert projets_a[0]['id'] == 'local-demo'
    assert projets_a[0]['local'] is True
    assert 'Projet local' in client_a.get('/projects').get_data(as_text=True)

    client_b = app.test_client()
    _connecter(client_b, "b@regie.test")
    assert client_b.get('/projects_list').get_json()['projects'] == []


def test_h_results_core_illisible_ne_casse_pas_liste(env):
    """h. results_core.json corrompu : /projects et /projects_list rendent 200."""
    app, session_factory, tmp_path = env
    _, org_a, _ = _utilisateur(session_factory, "a@regie.test", "Régie A")
    with session_factory() as session:
        session.add(Project(id='corrompu', slug='corrompu', name='Corrompu', org_id=org_a, nodes_count=1, pipes_count=1))
        session.commit()
    dossier = tmp_path / 'projects' / 'corrompu'
    dossier.mkdir(parents=True)
    (dossier / 'results_core.json').write_text('{json invalide', encoding='utf-8')

    client = app.test_client()
    _connecter(client, "a@regie.test")
    assert client.get('/projects').status_code == 200
    rep = client.get('/projects_list')
    assert rep.status_code == 200
    assert rep.get_json()['projects'][0]['status'] == 'non simulé'


def test_i_demo_model_absent_ignore(env):
    """i. demo-model absent : 200 et aucune carte demo-model."""
    app, session_factory, tmp_path = env
    _utilisateur(session_factory, "a@regie.test", "Régie A")
    _creer_demo(tmp_path)
    assert not (tmp_path / 'projects' / 'demo-model').exists()

    client = app.test_client()
    _connecter(client, "a@regie.test")
    page = client.get('/projects')
    assert page.status_code == 200
    assert 'demo-model' not in page.get_data(as_text=True)
    demos = client.get('/projects_list').get_json()['demonstrations']
    assert [d['id'] for d in demos] == ['SC2026-Base']


def test_sans_org_aucun_projet_disque_visible(env):
    """S2b-bis a. Sans organisation : aucun projet disque dans /projects, /projects_list ni /simulation ; démo visible."""
    app, session_factory, tmp_path = env
    _creer_demo(tmp_path)
    disque = tmp_path / 'projects' / 'projet-secret-disque'
    (disque / 'data').mkdir(parents=True)
    (disque / 'data' / 'secret.inp').write_text(MINI_INP, encoding='utf-8')
    with session_factory() as session:
        session.add(User(
            email="sansorg@regie.test", password_hash=hash_password(MDP),
            full_name="Sans Org", is_active=True, email_verified=True,
        ))
        session.commit()

    client = app.test_client()
    _connecter(client, "sansorg@regie.test")
    page_projets = client.get('/projects')
    assert page_projets.status_code == 200
    html_projets = page_projets.get_data(as_text=True)
    assert 'projet-secret-disque' not in html_projets
    assert 'Réseau SC2026' in html_projets

    donnees = client.get('/projects_list').get_json()
    assert donnees['projects'] == []
    assert [d['id'] for d in donnees['demonstrations']] == ['SC2026-Base']

    page_sim = client.get('/simulation')
    assert page_sim.status_code == 200
    assert 'projet-secret-disque' not in page_sim.get_data(as_text=True)


def test_dossiers_temporaires_uniques(env):
    """S2b-bis b. Deux appels avec le même nom donnent deux chemins distincts et le même nom de fichier."""
    import shutil

    from web_core.web_routes_projects import _chemin_temporaire_unique

    app, _, _ = env
    with app.app_context():
        d1, c1 = _chemin_temporaire_unique('reseau.inp')
        d2, c2 = _chemin_temporaire_unique('reseau.inp')
        try:
            assert c1 != c2
            assert d1 != d2
            assert Path(c1).name == 'reseau.inp'
            assert Path(c2).name == 'reseau.inp'
        finally:
            shutil.rmtree(d1, ignore_errors=True)
            shutil.rmtree(d2, ignore_errors=True)


def test_upload_folder_vide_apres_import_refus_et_copie(env):
    """S2b-bis c. UPLOAD_FOLDER est vide après import réussi, import invalide et copie."""
    import io

    app, session_factory, tmp_path = env
    _utilisateur(session_factory, "a@regie.test", "Régie A")
    _creer_demo(tmp_path)
    uploads = Path(app.config['UPLOAD_FOLDER'])
    if not uploads.is_absolute():
        uploads = tmp_path / uploads

    client = app.test_client()
    _connecter(client, "a@regie.test")

    rep_ok = client.post('/upload', data={
        'project_name': 'Import OK',
        'file': (io.BytesIO(MINI_INP.encode('utf-8')), 'meme_nom.inp'),
    }, content_type='multipart/form-data')
    assert rep_ok.status_code == 200
    assert list(uploads.iterdir()) == []

    rep_ko = client.post('/upload', data={
        'project_name': 'Import Invalide',
        'file': (io.BytesIO(b'pas un fichier epanet valide'), 'meme_nom.inp'),
    }, content_type='multipart/form-data')
    assert rep_ko.status_code == 400
    assert list(uploads.iterdir()) == []

    rep_copie = client.post('/projets/SC2026-Base/copier')
    assert rep_copie.status_code == 201
    assert list(uploads.iterdir()) == []


# ---------- S2c : atelier, résultats et galerie en lecture seule ----------
PAGES = ('/simulation/{}', '/simulation/{}/resultats', '/report/{}', '/outputs/{}')


def _boutons_masques(html):
    return 'data-lecture=' in html and 'id="terrainEnregistrer" hidden' in html


def test_lecture_seule_demonstration(env):
    """Chaque page annonce la démonstration et propose la copie ; les commandes d'écriture sont masquées."""
    app, session_factory, tmp_path = env
    _utilisateur(session_factory, "a@regie.test", "Régie A")
    demo = _creer_demo(tmp_path)
    client = app.test_client()
    _connecter(client, "a@regie.test")
    avant = _empreinte(demo)
    for page in PAGES:
        html = client.get(page.format('SC2026-Base')).get_data(as_text=True)
        assert 'Démonstration</span>' in html, page
        assert 'data-copier="SC2026-Base"' in html, page
    atelier = client.get('/simulation/SC2026-Base').get_data(as_text=True)
    assert _boutons_masques(atelier) and '<div hidden id="barreLancement">' in atelier
    # Les exports de la galerie sont faits dans le navigateur : rien à masquer, rien n'est écrit.
    assert 'id="galPng"' in client.get('/outputs/SC2026-Base').get_data(as_text=True)
    # Lire les unités ne crée aucun fichier dans la démonstration.
    assert client.get('/get_units/SC2026-Base').get_json()['success'] is True
    assert _empreinte(demo) == avant


def test_lecture_seule_selon_le_role(env):
    """Projet de l'organisation : modifiable pour le propriétaire, lecture seule pour un lecteur."""
    app, session_factory, tmp_path = env
    _uid, org_id, _slug = _utilisateur(session_factory, "a@regie.test", "Régie A")
    _membre(session_factory, org_id, "lecteur@regie.test", "viewer")
    with session_factory() as session:
        session.add(Project(id='reseau-a', slug='reseau-a', name='Réseau A', org_id=org_id, source_inp_key='reseau.inp'))
        session.commit()
    dossier = tmp_path / 'projects' / 'reseau-a' / 'data'
    dossier.mkdir(parents=True)
    (dossier / 'reseau.inp').write_text(MINI_INP, encoding='utf-8')

    client = app.test_client()
    _connecter(client, "a@regie.test")
    html = client.get('/simulation/reseau-a').get_data(as_text=True)
    assert 'data-lecture=' not in html and '<div class="hp-poste__lancer" id="barreLancement">' in html

    client = app.test_client()
    _connecter(client, "lecteur@regie.test")
    html = client.get('/simulation/reseau-a').get_data(as_text=True)
    assert _boutons_masques(html) and 'data-lecture="lecteur"' in html and 'data-copier' not in html


def test_choix_du_projet_propose_les_demonstrations(env):
    app, session_factory, tmp_path = env
    _utilisateur(session_factory, "a@regie.test", "Régie A")
    _creer_demo(tmp_path)
    client = app.test_client()
    _connecter(client, "a@regie.test")
    html = client.get('/simulation').get_data(as_text=True)
    assert 'Réseaux de démonstration' in html and 'data-copier="SC2026-Base"' in html


def test_enregistrer_les_unites_sans_fichier_prealable(env):
    app, session_factory, tmp_path = env
    _uid, org_id, _slug = _utilisateur(session_factory, "a@regie.test", "Régie A")
    with session_factory() as session:
        session.add(Project(id='reseau-a', slug='reseau-a', name='Réseau A', org_id=org_id, source_inp_key='reseau.inp'))
        session.commit()
    (tmp_path / 'projects' / 'reseau-a' / 'data').mkdir(parents=True)
    client = app.test_client()
    _connecter(client, "a@regie.test")
    assert client.post('/save_units/reseau-a', json={'working': {'pression': 'bar'}}).status_code == 200
    assert client.get('/get_units/reseau-a').get_json()['units']['working'] == {'pression': 'bar'}
