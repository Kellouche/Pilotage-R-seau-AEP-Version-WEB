"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Simulation simple isolée dans son processus : calculs simultanés identiques aux calculs seuls,
        progression sans mélange, arrêt réel, plantage, attente d'une place, sortie abondante,
        annulation définitive, délai dépassé, arrêt du serveur, aucun fichier temporaire restant.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import core.database
import core.processus_epanet as pe
from core.jobs import cancel_job, create_job, get_job_info, update_job_progress
from core.models import Base, Organization, Project
from core.tasks import simulation_tasks

RACINE = Path(__file__).resolve().parents[1]
ANCIENS = {'summary': {'ancien': True}, 'project_info': {}, 'simulation': {}}
VOLATILES = ('date', 'time', 'duree', 'duration', 'elapsed', 'generated', 'created', 'updated', 'path', 'audit_log',
             'profiles_loaded')  # compte les profils laissés par le calcul précédent du même projet

INP = """[TITLE]
 {titre}
[JUNCTIONS]
 J1 100 {demande}
 J2 95 4
 J3 90 3
[RESERVOIRS]
 R1 150
[PIPES]
 P1 R1 J1 1000 200 100 0 Open
 P2 J1 J2 500 150 100 0 Open
 P3 J2 J3 500 100 100 0 Open
[TIMES]
 Duration 24:00
 Hydraulic Timestep 1:00
[OPTIONS]
 Units LPS
 Headloss H-W
[COORDINATES]
 R1 0 0
 J1 100 0
 J2 200 0
 J3 300 50
[END]
"""


@pytest.fixture
def espace(monkeypatch, tmp_path):
    """Dossier de travail, base et dossier temporaire propres à chaque test."""
    monkeypatch.chdir(tmp_path)
    temporaires = tmp_path / 'temporaires'
    temporaires.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(temporaires))
    url = f"sqlite:///{(tmp_path / 'essai.db').as_posix()}"
    monkeypatch.setenv('DATABASE_URL', url)
    monkeypatch.setenv('FLASK_ENV', 'testing')
    monkeypatch.setenv('HYDROPILOT_TACHES_TEST', '1')
    moteur = create_engine(url)
    Base.metadata.create_all(moteur)
    fabrique = sessionmaker(bind=moteur, expire_on_commit=False)
    monkeypatch.setattr(core.database, '_engine', moteur)
    monkeypatch.setattr(core.database, '_session_factory', fabrique)
    yield tmp_path, fabrique
    assert list(temporaires.glob('hp_*')) == [], "fichiers temporaires restants"
    moteur.dispose()


def _creer_projet(espace, slug, demande=5):
    dossier, fabrique = espace
    data = dossier / 'projects' / slug / 'data'
    data.mkdir(parents=True)
    inp = data / f'{slug}.inp'
    inp.write_text(INP.format(titre=slug, demande=demande), encoding='utf-8')
    (data.parent / 'results_core.json').write_text(json.dumps(ANCIENS), encoding='utf-8')
    with fabrique() as session:
        org = Organization(name=slug, slug=f'org-{slug}')
        session.add(org)
        session.flush()
        projet = Project(org_id=org.id, slug=slug, name=slug)
        session.add(projet)
        session.commit()
        return create_job(session, org.id, projet.id, 'simulation').id, inp


def _etat(slug):
    return json.loads(Path(f'projects/{slug}/simulation_status.json').read_text(encoding='utf-8'))


def _resultats(slug):
    return json.loads(Path(f'projects/{slug}/results_core.json').read_text(encoding='utf-8'))


def _stable(valeur):
    if isinstance(valeur, dict):
        return {c: _stable(v) for c, v in valeur.items() if not any(m in c.lower() for m in VOLATILES)}
    return [_stable(v) for v in valeur] if isinstance(valeur, list) else valeur


def _vivant(pid):
    if os.name == 'nt':
        sortie = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, check=False)
        return str(pid).encode() in sortie.stdout
    try:
        os.kill(pid, 0)
        return Path(f'/proc/{pid}/stat').read_text().split()[2] != 'Z'
    except OSError:
        return False


def _attendre(condition, delai=60):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        if condition():
            return True
        time.sleep(0.05)
    return False


def _remplacer_calcul(monkeypatch, tache, **arguments):
    """execute_simulation_task lance une tâche de test à la place du calcul EPANET."""
    monkeypatch.setattr(simulation_tasks, 'executer_suivi', lambda _t, _a, **k: pe.executer_suivi(tache, arguments, **k))


def test_simulations_et_imports_simultanes(espace, monkeypatch):
    """a. 2 simulations et 6 imports à la fois : mêmes résultats que seuls, aucune progression mélangée."""
    monkeypatch.setattr(pe.BaseConfig, 'SIMULATIONS_PROCESSUS_MAX', 2)
    projets = {'reseau-a': _creer_projet(espace, 'reseau-a', 5), 'reseau-b': _creer_projet(espace, 'reseau-b', 9)}
    messages, executions = {}, []
    verrou = threading.Lock()
    vrai_suivi = simulation_tasks.update_job_progress

    def espion(**k):
        with verrou:
            messages.setdefault(k['project_slug'], []).append((k['job_id'], k.get('progress'), k.get('status')))
        return vrai_suivi(**k)

    monkeypatch.setattr(simulation_tasks, 'update_job_progress', espion)

    def simuler(slug):
        debut = time.monotonic()
        job, inp = projets[slug]
        simulation_tasks.execute_simulation_task(job, slug, str(inp.relative_to(espace[0])))
        with verrou:
            executions.append((debut, time.monotonic()))
        return _stable(_resultats(slug))

    def importer(i):
        source = espace[0] / f'import{i}.inp'
        source.write_text(INP.format(titre=i, demande=i + 1), encoding='utf-8')
        (espace[0] / 'projects' / f'import{i}').mkdir()
        return pe.executer('preparer_projet', {'inp_source': str(source), 'project_id': f'import{i}'}, attente_max_s=300, delai_s=300)

    seuls = {slug: simuler(slug) for slug in projets}
    assert 'ancien' not in seuls['reseau-a']['summary']
    assert seuls['reseau-a'] != seuls['reseau-b']
    messages.clear()
    executions.clear()
    with nouveaux_travaux(espace, projets):
        with ThreadPoolExecutor(8) as pool:
            calculs = {slug: pool.submit(simuler, slug) for slug in projets}
            imports = [pool.submit(importer, i) for i in range(6)]
            ensemble = {slug: c.result() for slug, c in calculs.items()}
            assert all(not i.result()['avertissement_disque'] and i.result()['network_profile'] for i in imports)

    assert ensemble == seuls
    assert max(d for d, _ in executions) < min(f for _, f in executions), "les calculs ne se sont pas chevauchés"
    for slug, (job, _inp) in projets.items():
        assert {j for j, _p, _s in messages[slug]} == {job}
        assert [s for _j, p, s in messages[slug] if s == 'completed' or p == 100] == ['completed']
        assert _etat(slug)['status'] == 'completed' and _etat(slug)['job_id'] == job


class nouveaux_travaux:
    """Donne un nouveau travail à chaque projet pour le second passage."""

    def __init__(self, espace, projets):
        self.fabrique, self.projets = espace[1], projets

    def __enter__(self):
        for slug, (ancien, inp) in list(self.projets.items()):
            with self.fabrique() as session:
                info = get_job_info(ancien)
                self.projets[slug] = (create_job(session, info['org_id'], info['project_id'], 'simulation').id, inp)

    def __exit__(self, *_):
        return False


@pytest.mark.parametrize('par', ['travail', 'fichier'])
def test_annulation_arrete_le_calcul(espace, monkeypatch, par):
    """b. L'arrêt tue le processus et son descendant ; l'état reste « cancelled », anciens résultats intacts."""
    job, inp = _creer_projet(espace, 'arret')
    _remplacer_calcul(monkeypatch, '_test_suivi_descendant')
    with ThreadPoolExecutor(1) as pool:
        calcul = pool.submit(simulation_tasks.execute_simulation_task, job, 'arret', str(inp))
        assert _attendre(lambda: (get_job_info(job) or {}).get('progress') == 40)
        pids = json.loads(get_job_info(job)['message'])
        assert all(_vivant(p) for p in pids)
        if par == 'travail':
            assert cancel_job(job, reason='Arrêt demandé')
        else:
            etat = {**_etat('arret'), 'status': 'cancelled', 'message': 'Arrêt demandé'}
            Path('projects/arret/simulation_status.json').write_text(json.dumps(etat), encoding='utf-8')
        assert _attendre(lambda: not any(_vivant(p) for p in pids), 5)
        assert calcul.result(timeout=30)['execution_status'] == 'cancelled'
    assert get_job_info(job)['status'] == 'cancelled'
    assert _etat('arret')['status'] == 'cancelled'
    assert _etat('arret')['message'] == 'Arrêt demandé'
    assert _resultats('arret') == ANCIENS


def test_plantage_du_calcul(espace, monkeypatch):
    """c. Le calcul plante : le serveur continue, l'état devient « failed », anciens résultats intacts."""
    job, inp = _creer_projet(espace, 'plantage')
    _remplacer_calcul(monkeypatch, '_test_suivi_crash')
    with pytest.raises(pe.ProcessusInterrompu):
        simulation_tasks.execute_simulation_task(job, 'plantage', str(inp))
    assert _etat('plantage')['status'] == get_job_info(job)['status'] == 'failed'
    assert 'Relancez la simulation' in _etat('plantage')['message']
    assert _resultats('plantage') == ANCIENS


def test_attente_d_une_place(espace, monkeypatch):
    """d. Limite à 1 : le deuxième attend puis se termine, le troisième est annulé pendant l'attente."""
    monkeypatch.setattr(pe.BaseConfig, 'SIMULATIONS_PROCESSUS_MAX', 1)
    monkeypatch.setattr(pe, 'RAPPEL_SUIVI_S', 0.5)
    arret_premier, arret_troisieme = threading.Event(), threading.Event()
    recus = {1: [], 2: [], 3: []}

    def lancer(numero, tache, arguments, annule):
        return pe.executer_suivi(tache, arguments, lambda _p, m: recus[numero].append(m), annule)

    with ThreadPoolExecutor(3) as pool:
        premier = pool.submit(lancer, 1, '_test_suivi_descendant', {}, arret_premier.is_set)
        assert _attendre(lambda: any(m.startswith('[') for m in recus[1]))  # son descendant existe : l'arrêt le voit
        deuxieme = pool.submit(lancer, 2, '_test_suivi_bavard', {'octets': 1024}, lambda: False)
        troisieme = pool.submit(lancer, 3, '_test_suivi_bavard', {'octets': 1024}, arret_troisieme.is_set)
        assert _attendre(lambda: len(recus[2]) >= 2 and len(recus[3]) >= 2)
        assert set(recus[2]) == set(recus[3]) == {pe.MESSAGE_ATTENTE}
        assert not deuxieme.done()
        arret_troisieme.set()
        with pytest.raises(pe.CalculAnnule):
            troisieme.result(timeout=30)
        arret_premier.set()
        with pytest.raises(pe.CalculAnnule):
            premier.result(timeout=30)
        assert deuxieme.result(timeout=60) == {'fini': True}


def test_sortie_abondante(espace):
    """e. 5 Mo sur la sortie standard ne bloquent pas le calcul."""
    octets = 5 * 1024 * 1024
    assert pe.executer_suivi('_test_suivi_bavard', {'octets': octets}, lambda *_: None, lambda: False, 120) == {'fini': True}


def test_annulation_definitive(espace):
    """f. Une progression tardive ne réécrit pas « cancelled » ; un nouveau calcul écrit normalement."""
    job, _inp = _creer_projet(espace, 'definitif')
    update_job_progress(job, 30, 'En cours', 'running', project_slug='definitif')
    cancel_job(job)
    for progression, statut in ((60, 'running'), (100, 'completed'), (0, 'failed')):
        update_job_progress(job, progression, 'Tardif', statut, project_slug='definitif')
        assert get_job_info(job)['status'] == _etat('definitif')['status'] == 'cancelled'
        assert get_job_info(job)['progress'] == 30

    info = get_job_info(job)
    with espace[1]() as session:
        nouveau = create_job(session, info['org_id'], info['project_id'], 'simulation').id
    update_job_progress(nouveau, 10, 'Nouveau', 'running', project_slug='definitif')
    update_job_progress(job, 90, 'Tardif', 'running', project_slug='definitif')
    assert _etat('definitif')['job_id'] == nouveau and _etat('definitif')['status'] == 'running'

    # Travail absent de la base : seul le fichier d'état fait foi.
    Path('projects/definitif/simulation_status.json').write_text(
        json.dumps({'job_id': 'local', 'status': 'cancelled'}), encoding='utf-8')
    update_job_progress('local', 50, 'Tardif', 'running', project_slug='definitif')
    assert _etat('definitif')['status'] == 'cancelled'


def test_delai_depasse(espace):
    """g. Délai dépassé : le processus et son descendant sont tués."""
    recus = []
    with pytest.raises(pe.ProcessusInterrompu, match='durée maximale'):
        pe.executer_suivi('_test_suivi_descendant', {}, lambda _p, m: recus.append(m), lambda: False, 12)
    pids = json.loads(recus[-1])
    assert _attendre(lambda: not any(_vivant(p) for p in pids), 5)


def test_calcul_arrete_avec_le_serveur(espace):
    """h. Si le serveur disparaît, son calcul s'arrête au lieu de continuer à écrire dans le projet."""
    script = (
        "import core.processus_epanet as pe\n"
        "pe.executer_suivi('_test_suivi_descendant', {}, lambda p, m: print(m, flush=True), lambda: False)\n"
    )
    serveur = subprocess.Popen(
        [getattr(sys, '_base_executable', sys.executable), '-c', script], stdout=subprocess.PIPE, text=True,
        env={**os.environ, 'PYTHONPATH': os.pathsep.join([str(RACINE), *sys.path]), 'TMP': tempfile.gettempdir(),
             'TEMP': tempfile.gettempdir(), 'TMPDIR': tempfile.gettempdir()},
    )
    pid_calcul, pid_descendant = json.loads(serveur.stdout.readline())
    try:
        serveur.kill()
        serveur.wait(timeout=10)
        assert _attendre(lambda: not _vivant(pid_calcul) and not _vivant(pid_descendant), 10)
    finally:
        serveur.stdout.close()
        for dossier in Path(tempfile.gettempdir()).glob('hp_calcul_*'):
            pe._supprimer_dossier(dossier)


def test_tache_non_autorisee(espace, monkeypatch):
    monkeypatch.delenv('HYDROPILOT_TACHES_TEST')
    for tache in ('_test_suivi_bavard', 'preparer_projet', 'inconnue'):
        with pytest.raises(ValueError):
            pe.executer_suivi(tache, {}, lambda *_: None, lambda: False)
