"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-22
Objet : Validation de la réservation atomique d'identifiant projet par le système de
        fichiers (deux vrais processus Python concurrents), du nettoyage complet sur
        erreur d'insertion en base sans fuite SQL, du paramètre dossier_reserve de
        create_project et du comportement ServeurOccupe sur les routes terrain et
        concordance().
"""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import core.calage_terrain as ct
import core.creation_projet as cp
import core.database
import core.processus_epanet as pe
from core.auth import create_user_with_org
from core.models import Base, Project
from core.project_manager import create_project
from hydropilot import create_app

RACINE = Path(__file__).resolve().parents[1]
MDP = "MotDePasseTest123!"

INP_TEMPLATE = """[TITLE]
 {titre}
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
 Duration 4:00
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
    db_url = f"sqlite:///{tmp_path / 'reserv.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SECRET_KEY", "test-secret-reservation-123456")
    monkeypatch.setenv("FLASK_ENV", "testing")
    engine = create_engine(db_url, echo=False)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(core.database, "_engine", engine)
    monkeypatch.setattr(core.database, "_session_factory", session_factory)
    app = create_app("testing")
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, AUTH_REQUIRED=True)
    return app, session_factory, tmp_path


_SCRIPT_PROCESSUS = """
import io, json, os, sys
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import core.database
from hydropilot import create_app

tmp = Path(sys.argv[1])
email = sys.argv[2]
titre = sys.argv[3]
pret_fichier = Path(sys.argv[4])
go_fichier = Path(sys.argv[5])
sortie_fichier = Path(sys.argv[6])

os.chdir(tmp)
db_url = f'sqlite:///{tmp / "concurrence.db"}'
os.environ['DATABASE_URL'] = db_url
os.environ['SECRET_KEY'] = 'test-secret-2-processus-123456'
os.environ['FLASK_ENV'] = 'testing'

engine = create_engine(db_url, echo=False, connect_args={'timeout': 30})
sf = sessionmaker(bind=engine, expire_on_commit=False)
core.database._engine = engine
core.database._session_factory = sf
app = create_app('testing')
app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, AUTH_REQUIRED=True)

client = app.test_client()
client.post('/login', data={'email': email, 'password': 'MotDePasseTest123!'})

inp = f'''[TITLE]
 {titre}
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
 Duration 4:00
[COORDINATES]
 R1 0 0
 J1 100 0
 J2 200 0
[END]
'''.encode('utf-8')

pret_fichier.write_text('ok', encoding='utf-8')
while not go_fichier.exists():
    pass

rep = client.post(
    '/upload',
    data={'project_name': 'Projet Commun', 'file': (io.BytesIO(inp), 'reseau.inp')},
    content_type='multipart/form-data',
)
sortie_fichier.write_text(json.dumps({
    'status': rep.status_code,
    'body': rep.get_json(silent=True) or {'raw': rep.get_data(as_text=True)},
}), encoding='utf-8')
"""


@pytest.mark.parametrize('essai', [1, 2, 3])
def test_a_deux_processus_meme_nom_projet(essai):
    """a. Deux vrais processus Python importent en même temps le même nom de projet."""
    tmp = Path(tempfile.mkdtemp(prefix=f'hp_e1abis_{essai}_'))
    try:
        (tmp / 'projects').mkdir()
        (tmp / 'uploads').mkdir()
        db_file = tmp / 'concurrence.db'
        db_url = f'sqlite:///{db_file}'
        engine = create_engine(db_url, echo=False, connect_args={'timeout': 30})
        Base.metadata.create_all(engine)
        sf = sessionmaker(bind=engine, expire_on_commit=False)
        with sf() as s:
            _, org_a, _ = create_user_with_org(session=s, email='a@regie.test', password=MDP, org_name='Org A', role='owner', billing_plan='exploitation')
            _, org_b, _ = create_user_with_org(session=s, email='b@regie.test', password=MDP, org_name='Org B', role='owner', billing_plan='exploitation')
            org_a_id, org_b_id = str(org_a.id), str(org_b.id)
        engine.dispose()

        env_proc = os.environ.copy()
        env_proc['PYTHONPATH'] = str(RACINE)
        pret_a, pret_b = tmp / 'pret_a', tmp / 'pret_b'
        go = tmp / 'go'
        out_a, out_b = tmp / 'out_a.json', tmp / 'out_b.json'

        pa = subprocess.Popen(
            [sys.executable, '-W', 'ignore', '-c', _SCRIPT_PROCESSUS, str(tmp), 'a@regie.test', 'TITRE_ORG_A', str(pret_a), str(go), str(out_a)],
            env=env_proc, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        pb = subprocess.Popen(
            [sys.executable, '-W', 'ignore', '-c', _SCRIPT_PROCESSUS, str(tmp), 'b@regie.test', 'TITRE_ORG_B', str(pret_b), str(go), str(out_b)],
            env=env_proc, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            while not (pret_a.exists() and pret_b.exists()):
                if pa.poll() is not None or pb.poll() is not None:
                    break
            go.write_text('go', encoding='utf-8')
            _, err_a = pa.communicate(timeout=90)
            _, err_b = pb.communicate(timeout=90)
        finally:
            for p in (pa, pb):
                if p.poll() is None:
                    p.kill()

        assert pa.returncode == 0, f"Processus A échoué : {err_a[-500:]}"
        assert pb.returncode == 0, f"Processus B échoué : {err_b[-500:]}"
        res_a = json.loads(out_a.read_text(encoding='utf-8'))
        res_b = json.loads(out_b.read_text(encoding='utf-8'))
        assert res_a['status'] == 200, (essai, res_a)
        assert res_b['status'] == 200, (essai, res_b)

        id_a = res_a['body']['project_id']
        id_b = res_b['body']['project_id']
        assert id_a != id_b, (essai, id_a, id_b)

        engine2 = create_engine(db_url, echo=False)
        sf2 = sessionmaker(bind=engine2)
        with sf2() as s:
            pa_db = s.get(Project, id_a)
            pb_db = s.get(Project, id_b)
            assert pa_db is not None and str(pa_db.org_id) == org_a_id
            assert pb_db is not None and str(pb_db.org_id) == org_b_id
        engine2.dispose()

        inp_a = (tmp / 'projects' / id_a / 'data' / 'reseau.inp').read_text(encoding='utf-8')
        inp_b = (tmp / 'projects' / id_b / 'data' / 'reseau.inp').read_text(encoding='utf-8')
        assert 'TITRE_ORG_A' in inp_a and 'TITRE_ORG_B' not in inp_a
        assert 'TITRE_ORG_B' in inp_b and 'TITRE_ORG_A' not in inp_b
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_b_echec_base_nettoie_sans_fuite_sql(env, monkeypatch):
    """b. Échec d'insertion en base : dossier supprimé, voisin intact, aucune fuite SQL."""
    app, session_factory, tmp_path = env
    with session_factory() as s:
        create_user_with_org(session=s, email='a@regie.test', password=MDP, org_name='Régie A', role='owner')

    voisin = tmp_path / 'projects' / 'voisin'
    voisin.mkdir()
    (voisin / 'temoin.txt').write_text('intact', encoding='utf-8')

    class SessionEchec:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def add(self, obj):
            pass

        def commit(self):
            raise RuntimeError('sqlite3.IntegrityError: UNIQUE constraint failed SQL details')

    vrai_get_db = cp.get_db_session
    appels = {'n': 0}

    def faux_get_db():
        appels['n'] += 1
        # Premier appel : contrôle quota projets ; second appel : insertion
        if appels['n'] >= 2:
            return SessionEchec()
        return vrai_get_db()

    monkeypatch.setattr(cp, 'get_db_session', faux_get_db)

    client = app.test_client()
    client.post('/login', data={'email': 'a@regie.test', 'password': MDP})
    rep = client.post('/upload', data={
        'project_name': 'EchecBase',
        'file': (io.BytesIO(INP_TEMPLATE.format(titre='x').encode('utf-8')), 'x.inp'),
    }, content_type='multipart/form-data')
    assert rep.status_code == 500
    msg = rep.get_json()['error']
    assert 'sql' not in msg.lower()
    assert 'sqlite' not in msg.lower()
    assert not (tmp_path / 'projects' / 'EchecBase').exists()
    assert (voisin / 'temoin.txt').read_text(encoding='utf-8') == 'intact'


def test_c_collision_simulee_mkdir_suffixe(env, monkeypatch):
    """c. Collision au mkdir : le dossier existant garde son contenu, le nouveau reçoit un suffixe."""
    app, session_factory, tmp_path = env
    with session_factory() as s:
        create_user_with_org(session=s, email='a@regie.test', password=MDP, org_name='Régie A', role='owner')

    existant = tmp_path / 'projects' / 'MonProjet'
    existant.mkdir()
    (existant / 'marqueur.txt').write_text('protege', encoding='utf-8')

    # Forcer resoudre_identifiant_import à rendre 'MonProjet' la première fois
    reelle = cp.resoudre_identifiant_import
    compteur = {'n': 0}

    def presque_reelle(pid, org, racine_projets='projects'):
        compteur['n'] += 1
        if compteur['n'] == 1:
            return 'MonProjet'
        return reelle(pid, org, racine_projets)

    monkeypatch.setattr(cp, 'resoudre_identifiant_import', presque_reelle)

    client = app.test_client()
    client.post('/login', data={'email': 'a@regie.test', 'password': MDP})
    rep = client.post('/upload', data={
        'project_name': 'MonProjet',
        'file': (io.BytesIO(INP_TEMPLATE.format(titre='nouveau').encode('utf-8')), 'n.inp'),
    }, content_type='multipart/form-data')
    assert rep.status_code == 200
    nouvel_id = rep.get_json()['project_id']
    assert nouvel_id != 'MonProjet' and nouvel_id.startswith('MonProjet-')
    assert (existant / 'marqueur.txt').read_text(encoding='utf-8') == 'protege'


def test_d_create_project_dossier_reserve(tmp_path, monkeypatch):
    """d. create_project : dossier vide accepté si dossier_reserve=True, non vide refusé, défaut inchangé."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'projects').mkdir()
    inp = tmp_path / 'modele.inp'
    inp.write_text(INP_TEMPLATE.format(titre='reserve'), encoding='utf-8')

    # Dossier vide + défaut (False) -> refusé
    vide = tmp_path / 'projects' / 'VideDefaut'
    vide.mkdir()
    with pytest.raises(FileExistsError):
        create_project('VideDefaut', str(inp))

    # Dossier vide + dossier_reserve=True -> accepté
    cree = create_project('VideDefaut', str(inp), dossier_reserve=True)
    assert (cree / 'data' / 'modele.inp').is_file()

    # Dossier non vide + dossier_reserve=True -> refusé
    non_vide = tmp_path / 'projects' / 'NonVide'
    non_vide.mkdir()
    (non_vide / 'garde.txt').write_text('ici', encoding='utf-8')
    with pytest.raises(FileExistsError):
        create_project('NonVide', str(inp), dossier_reserve=True)


def test_e_serveur_occupe_terrain_et_concordance(env, monkeypatch):
    """e. ServeurOccupe : 503 sur aperçu terrain ; concordance n'écrit pas concordance.json."""
    app, session_factory, tmp_path = env
    with session_factory() as s:
        _, org_a, _ = create_user_with_org(session=s, email='a@regie.test', password=MDP, org_name='Régie A', role='owner')
        s.add(Project(id='p-terrain', slug='p-terrain', name='PT', org_id=str(org_a.id), nodes_count=2, pipes_count=2))
        s.commit()

    from core.donnees_terrain import enregistrer
    projet = tmp_path / 'projects' / 'p-terrain'
    (projet / 'data').mkdir(parents=True)
    (projet / 'data' / 'p.inp').write_text(INP_TEMPLATE.format(titre='t'), encoding='utf-8')
    enregistrer(projet, {
        'mesures': [
            {'grandeur': 'pression', 'element': 'J1', 'date_heure': '2026-12-22 01:00:00', 'valeur': 30.0},
            {'grandeur': 'debit_entrant', 'element': 'R1', 'date_heure': '2026-12-22 01:00:00', 'valeur': 9.0},
        ],
        'consommateurs': [],
        'profil': None,
        'caler': False,
    })

    def faux_occupe(*args, **kwargs):
        raise pe.ServeurOccupe('occupé')

    monkeypatch.setattr('web_core.web_routes_terrain.apercu_isole', faux_occupe)
    client = app.test_client()
    client.post('/login', data={'email': 'a@regie.test', 'password': MDP})
    rep = client.post('/donnees_terrain/p-terrain/apercu', json={
        'mesures': [], 'consommateurs': [], 'profil': None, 'caler': False,
    })
    assert rep.status_code == 503
    assert rep.get_json()['error'] == 'Le serveur traite déjà plusieurs réseaux. Réessayez dans une minute.'

    monkeypatch.setattr(ct, 'apercu_isole', faux_occupe)
    resultat = ct.concordance(projet)
    assert resultat['ok'] is False
    assert resultat['detail'] == 'comparaison avec EPANET différée : serveur occupé'
    assert not (projet / 'inputs' / 'terrain' / 'concordance.json').exists()
