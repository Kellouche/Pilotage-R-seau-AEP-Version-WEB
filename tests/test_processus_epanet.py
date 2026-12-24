"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-22
Objet : Validation de core/processus_epanet.py (exécution isolée d'EPANET dans un
        sous-processus) : tâche normale, ErreurTache, refus de tâche inconnue,
        plantage simulé, délai dépassé, limite de concurrence, 6 imports simultanés
        (répétés 3 fois) et 4 copies simultanées dans un sous-processus Python,
        nettoyage sur 422/503, parité apercu()/apercu_isole() et absence de fichiers
        temporaires résiduels.
"""

import io
import os
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import core.creation_projet as cp
import core.database
import core.processus_epanet as pe
from core.auth import create_user_with_org
from core.calage_terrain import apercu, apercu_isole
from core.models import Base, Project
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
    db_url = f"sqlite:///{tmp_path / 'epanet_iso.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SECRET_KEY", "test-secret-epanet-isole-123456")
    monkeypatch.setenv("FLASK_ENV", "testing")
    engine = create_engine(db_url, echo=False)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(core.database, "_engine", engine)
    monkeypatch.setattr(core.database, "_session_factory", session_factory)
    app = create_app("testing")
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, AUTH_REQUIRED=True)
    return app, session_factory, tmp_path


@pytest.fixture(autouse=True)
def dossier_temporaire_propre(tmp_path, monkeypatch):
    """Dossier temporaire propre à chaque test : d'autres essais en parallèle ne faussent pas le contrôle."""
    monkeypatch.setattr(tempfile, 'tempdir', str(tmp_path))


def _hp_temp_files() -> set[str]:
    dossier = Path(tempfile.gettempdir())
    return {p.name for p in dossier.glob('hp_epanet_*.json')}


def test_a_tache_normale_erreur_et_inconnue(monkeypatch):
    """a. Tâche normale, ErreurTache, et refus des tâches inconnues ou de test sans drapeau."""
    monkeypatch.delenv('HYDROPILOT_TACHES_TEST', raising=False)
    with pytest.raises(ValueError):
        pe.executer('_test_ok', {'x': 1})
    with pytest.raises(ValueError):
        pe.executer('module.externe:fonction', {})

    monkeypatch.setenv('HYDROPILOT_TACHES_TEST', '1')
    avant = _hp_temp_files()
    assert pe.executer('_test_ok', {'valeur': 42}) == {'echo': {'valeur': 42}}

    with pytest.raises(pe.ErreurTache) as exc:
        pe.executer('_test_erreur', {'message': 'panne attendue'})
    assert exc.value.type_erreur == 'ValueError'
    assert 'panne attendue' in exc.value.message_erreur
    assert _hp_temp_files() == avant


def test_b_plantage_simule_et_i_pas_de_fichier_temp(monkeypatch):
    """b & i. Plantage os._exit : ProcessusInterrompu, l'appelant continue, aucun temporaire."""
    monkeypatch.setenv('HYDROPILOT_TACHES_TEST', '1')
    avant = _hp_temp_files()
    with pytest.raises(pe.ProcessusInterrompu):
        pe.executer('_test_crash', {})
    assert _hp_temp_files() == avant


def test_c_delai_depasse_processus_tue(monkeypatch):
    """c. Délai dépassé : ProcessusInterrompu et processus arrêté."""
    monkeypatch.setenv('HYDROPILOT_TACHES_TEST', '1')
    avant = _hp_temp_files()
    debut = time.perf_counter()
    with pytest.raises(pe.ProcessusInterrompu):
        pe.executer('_test_lent', {'secondes': 15}, delai_s=1.0)
    duree = time.perf_counter() - debut
    assert duree < 10.0
    assert _hp_temp_files() == avant


def test_d_limite_processus_et_serveur_occupe(monkeypatch):
    """d. Jamais plus de EPANET_PROCESSUS_MAX à la fois ; ServeurOccupe après attente."""
    monkeypatch.setenv('HYDROPILOT_TACHES_TEST', '1')
    monkeypatch.setattr(pe.BaseConfig, 'EPANET_PROCESSUS_MAX', 1)
    monkeypatch.setattr(pe, '_semaphore_actif', None)
    monkeypatch.setattr(pe, '_limite_semaphore', None)

    resultats = []
    verrou = threading.Lock()

    def appeler():
        try:
            r = pe.executer('_test_lent', {'secondes': 1.2}, delai_s=60.0, attente_max_s=0.2)
            with verrou:
                resultats.append(('ok', r))
        except pe.ServeurOccupe:
            with verrou:
                resultats.append(('occupe', None))

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(appeler)
        time.sleep(0.1)
        f2 = pool.submit(appeler)
        f1.result()
        f2.result()

    statuts = sorted(s for s, _ in resultats)
    assert statuts == ['occupe', 'ok']


def _script_six_uploads() -> str:
    return """
import io, os, shutil, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import core.database
from core.auth import create_user_with_org
from core.models import Base
from hydropilot import create_app

INP = '''[TITLE]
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
'''

tmp = Path(tempfile.mkdtemp(prefix='hp_e1a_6u_'))
try:
    os.chdir(tmp)
    (tmp / 'projects').mkdir()
    (tmp / 'uploads').mkdir()
    db_file = tmp / 'db.sqlite'
    db_url = f'sqlite:///{db_file}'
    os.environ['DATABASE_URL'] = db_url
    os.environ['SECRET_KEY'] = 'test-secret-6-uploads-123456'
    os.environ['FLASK_ENV'] = 'testing'
    engine = create_engine(db_url, echo=False, connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    sf = sessionmaker(bind=engine, expire_on_commit=False)
    core.database._engine = engine
    core.database._session_factory = sf
    app = create_app('testing')
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, AUTH_REQUIRED=True)

    comptes = []
    with sf() as s:
        for i in range(6):
            email = f'u{i}@regie.test'
            create_user_with_org(session=s, email=email, password='MotDePasseTest123!', org_name=f'Org {i}', role='owner', billing_plan='exploitation')
            comptes.append((i, email))

    def un_import(item):
        i, email = item
        marqueur = f'MARQUEUR_RESEAU_{i}'
        contenu = INP.format(titre=marqueur).encode('utf-8')
        c = app.test_client()
        assert c.post('/login', data={'email': email, 'password': 'MotDePasseTest123!'}).status_code in (200, 302)
        r = c.post('/upload', data={'project_name': f'Reseau {i}', 'file': (io.BytesIO(contenu), 'reseau.inp')}, content_type='multipart/form-data')
        assert r.status_code == 200, (i, r.status_code, r.get_data(as_text=True))
        pid = r.get_json()['project_id']
        inp_cree = (tmp / 'projects' / pid / 'data' / 'reseau.inp').read_text(encoding='utf-8')
        assert marqueur in inp_cree, (i, pid)
        return pid

    with ThreadPoolExecutor(max_workers=6) as pool:
        ids = list(pool.map(un_import, comptes))
    assert len(set(ids)) == 6
    print('OK_6_UPLOADS')
finally:
    os.chdir(str(Path(tmp).parent))
    shutil.rmtree(tmp, ignore_errors=True)
"""


@pytest.mark.parametrize('essai', [1, 2, 3])
def test_e_six_uploads_simultanes(essai):
    """e. Six POST /upload simultanés (même nom, contenus distincts), répétés 3 fois."""
    env = os.environ.copy()
    env['PYTHONPATH'] = str(RACINE)
    proc = subprocess.run(
        [sys.executable, '-W', 'ignore', '-c', _script_six_uploads()],
        capture_output=True, text=True, encoding='utf-8', errors='replace',
        cwd=str(RACINE), env=env, timeout=120, check=False,
    )
    assert proc.returncode == 0, f"Essai {essai} échoué (code {proc.returncode}): {proc.stderr[-800:]}\n{proc.stdout[-400:]}"
    assert 'OK_6_UPLOADS' in proc.stdout


def test_f_quatre_copies_simultanees():
    """f. Quatre copies de démonstration simultanées dans un sous-processus Python."""
    script = """
import os, shutil, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import core.database
from core.auth import create_user_with_org
from core.models import Base
from hydropilot import create_app

tmp = Path(tempfile.mkdtemp(prefix='hp_e1a_4c_'))
try:
    os.chdir(tmp)
    (tmp / 'projects' / 'SC2026-Base' / 'data').mkdir(parents=True)
    (tmp / 'uploads').mkdir()
    src = Path(os.environ['HP_DEMO_INP']).read_bytes()
    (tmp / 'projects' / 'SC2026-Base' / 'data' / 'SC2026-Base.inp').write_bytes(src)
    db_file = tmp / 'db.sqlite'
    db_url = f'sqlite:///{db_file}'
    os.environ['DATABASE_URL'] = db_url
    os.environ['SECRET_KEY'] = 'test-secret-4-copies-123456'
    os.environ['FLASK_ENV'] = 'testing'
    engine = create_engine(db_url, echo=False, connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    sf = sessionmaker(bind=engine, expire_on_commit=False)
    core.database._engine = engine
    core.database._session_factory = sf
    app = create_app('testing')
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, AUTH_REQUIRED=True)

    comptes = []
    with sf() as s:
        for i in range(4):
            email = f'c{i}@regie.test'
            create_user_with_org(session=s, email=email, password='MotDePasseTest123!', org_name=f'OrgC {i}', role='owner', billing_plan='exploitation')
            comptes.append((i, email))

    def une_copie(item):
        i, email = item
        c = app.test_client()
        assert c.post('/login', data={'email': email, 'password': 'MotDePasseTest123!'}).status_code in (200, 302)
        r = c.post('/projets/SC2026-Base/copier')
        assert r.status_code == 201, (i, r.status_code, r.get_data(as_text=True))
        return r.get_json()['project_id']

    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = list(pool.map(une_copie, comptes))
    assert len(set(ids)) == 4
    print('OK_4_COPIES')
finally:
    os.chdir(str(Path(tmp).parent))
    shutil.rmtree(tmp, ignore_errors=True)
"""
    demo_inp = RACINE / 'projects' / 'SC2026-Base' / 'data' / 'SC2026-Base.inp'
    if not demo_inp.is_file():
        pytest.skip('SC2026-Base.inp absent')
    env = os.environ.copy()
    env['PYTHONPATH'] = str(RACINE)
    env['HP_DEMO_INP'] = str(demo_inp)
    proc = subprocess.run(
        [sys.executable, '-W', 'ignore', '-c', script],
        capture_output=True, text=True, encoding='utf-8', errors='replace',
        cwd=str(RACINE), env=env, timeout=120, check=False,
    )
    assert proc.returncode == 0, f"Échec copies (code {proc.returncode}): {proc.stderr[-800:]}\n{proc.stdout[-400:]}"
    assert 'OK_4_COPIES' in proc.stdout


def test_g_nettoyage_sur_interrompu_et_occupe(env, monkeypatch):
    """g. ProcessusInterrompu -> 422 et ServeurOccupe -> 503 ; rien ne reste, voisin intact."""
    app, session_factory, tmp_path = env
    with session_factory() as s:
        create_user_with_org(session=s, email='a@regie.test', password=MDP, org_name='Régie A', role='owner')

    voisin = tmp_path / 'projects' / 'voisin'
    voisin.mkdir()
    (voisin / 'temoin.txt').write_text('intact', encoding='utf-8')

    client = app.test_client()
    client.post('/login', data={'email': 'a@regie.test', 'password': MDP})

    def faux_crash(*args, **kwargs):
        (tmp_path / 'projects' / 'EchecCrash').mkdir(exist_ok=True)
        raise pe.ProcessusInterrompu('crash simulé')

    monkeypatch.setattr(cp, 'executer', faux_crash)
    r422 = client.post('/upload', data={
        'project_name': 'EchecCrash',
        'file': (io.BytesIO(INP_TEMPLATE.format(titre='x').encode('utf-8')), 'x.inp'),
    }, content_type='multipart/form-data')
    assert r422.status_code == 422
    assert r422.get_json()['error'] == "EPANET n'a pas pu lire ce réseau : import annulé."
    assert not (tmp_path / 'projects' / 'EchecCrash').exists()
    with session_factory() as s:
        assert s.execute(select(Project)).scalars().all() == []

    def faux_occupe(*args, **kwargs):
        raise pe.ServeurOccupe('occupé')

    monkeypatch.setattr(cp, 'executer', faux_occupe)
    r503 = client.post('/upload', data={
        'project_name': 'EchecOccupe',
        'file': (io.BytesIO(INP_TEMPLATE.format(titre='y').encode('utf-8')), 'y.inp'),
    }, content_type='multipart/form-data')
    assert r503.status_code == 503
    assert r503.get_json()['error'] == "Le serveur traite déjà plusieurs réseaux. Réessayez dans une minute."
    assert not (tmp_path / 'projects' / 'EchecOccupe').exists()
    assert (voisin / 'temoin.txt').read_text(encoding='utf-8') == 'intact'


def test_h_parite_apercu_et_apercu_isole(tmp_path):
    """h. Même résultat par apercu() et par apercu_isole()."""
    inp = tmp_path / 'modele.inp'
    inp.write_text(INP_TEMPLATE.format(titre='parite'), encoding='utf-8')
    donnees = {'profil': None, 'consommateurs': [], 'mesures': [], 'caler': False}
    direct = apercu(inp, donnees)
    isole = apercu_isole(inp, donnees)
    assert isole == direct


def test_le_calcul_reprend_la_base_de_repli(monkeypatch):
    """Serveur replié sur SQLite : le calcul n'attend pas PostgreSQL à son tour. Sinon, rien n'est changé."""
    from core import database
    from core.processus_epanet import _env_sous_processus
    monkeypatch.setenv('DATABASE_URL', 'postgresql://hote-injoignable/base')
    monkeypatch.setattr(database, '_current_db_url', 'sqlite:///hydropilot_local.db')
    assert _env_sous_processus()['DATABASE_URL'] == 'sqlite:///hydropilot_local.db'
    monkeypatch.setattr(database, '_current_db_url', 'postgresql://hote/base')
    assert _env_sous_processus()['DATABASE_URL'] == 'postgresql://hote-injoignable/base'
