"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-25
Objet : Comparaison des 4 scénarios et calcul détaillé dans leur propre processus : parcours complet par
        les routes, arrêt réel, anciens résultats rendus après un arrêt ou un échec, état jamais lu à moitié.
"""

import json
import os
import subprocess
import threading
import time
from pathlib import Path

import pytest
from test_simulation_isolee import ANCIENS, INP, _attendre

import core.processus_epanet as pe
from core.etat_calcul import ecrire_etat, lire_etat
from core.tasks import workflow_tasks
from hydropilot import create_app

RACINE = Path(__file__).resolve().parents[1]
RAPIDE = {'skipPdfReports': True, 'skipPressureProfiles': True}
SCENARIOS = {'NORMAL', 'JOUR', 'NUIT', 'POINTE'}


@pytest.fixture
def client(monkeypatch, tmp_path, connecter):
    app = create_app('testing')
    monkeypatch.chdir(tmp_path)
    data = tmp_path / 'projects' / 'essai' / 'data'
    data.mkdir(parents=True)
    (data / 'essai.inp').write_text(INP.format(titre='essai', demande=9), encoding='utf-8')
    return connecter(app)


def _dossier():
    return Path('projects/essai')


def _lire(nom):
    for _ in range(20):   # sous Windows, un fichier que le serveur remplace refuse la lecture un court instant
        try:
            return json.loads((_dossier() / nom).read_text(encoding='utf-8'))
        except PermissionError:
            time.sleep(0.05)
    return json.loads((_dossier() / nom).read_text(encoding='utf-8'))


def _processus_de_calcul(tache):
    """Nombre de processus de calcul de ce type, sur toute la machine."""
    if os.name == 'nt':
        commande = ['powershell', '-NoProfile', '-Command',
                    "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | ForEach-Object CommandLine"]
    else:
        commande = ['ps', '-eo', 'args']
    sortie = subprocess.run(commande, capture_output=True, check=False).stdout
    return sortie.count(f'core.processus_epanet {tache} '.encode())


def test_comparaison_puis_calcul_detaille(client):
    messages = []
    vrai = workflow_tasks.ecrire_etat

    def espion(dossier, etat):
        messages.append((etat['progress'], etat['message']))
        vrai(dossier, etat)

    workflow_tasks.ecrire_etat = espion
    try:
        assert client.post('/run_auto_workflow', json={'project_id': 'essai', 'config': RAPIDE}).status_code == 200
        assert client.post('/run_auto_workflow', json={'project_id': 'essai'}).status_code == 409
        assert _attendre(lambda: lire_etat(_dossier()).get('status') != 'running', 300)
        etat = lire_etat(_dossier())
        assert etat['status'] == 'awaiting_confirmation', etat.get('message')
        assert etat['readiness_gate'] and etat['simulation_mode']
        progressions = [p for p, _ in messages]
        assert progressions == sorted(progressions)
        for nom in ('Normal (1/4)', 'Jour (2/4)', 'Nuit (3/4)', 'Pointe (4/4)'):
            assert any(nom in m for _, m in messages)

        workflow = _lire('results_core.json')['workflow_auto']
        assert workflow['phase'] == 'screening_completed'
        assert {s['scenario'] for s in workflow['screening_summary']} == SCENARIOS
        assert {p.name for p in (_dossier() / 'outputs/scenarios').iterdir()} == SCENARIOS

        assert client.post('/run_auto_workflow_continue', json={'project_id': 'essai'}).status_code == 200
        assert _attendre(lambda: lire_etat(_dossier()).get('status') != 'running', 200)
        assert lire_etat(_dossier())['status'] == 'completed', lire_etat(_dossier()).get('message')
        detail = _lire('results_core.json')['workflow_auto']
        assert detail['phase'] == 'detailed_completed'
        assert detail['detailed_simulation_scenario'] == workflow['worst_scenario']
        assert _attendre(lambda: not (_dossier() / 'workflow_auto_pending.json').exists(), 5)
    finally:
        workflow_tasks.ecrire_etat = vrai


def test_arret_pendant_la_comparaison(client):
    """L'arrêt tue le calcul ; les résultats d'un scénario isolé ne remplacent pas les anciens."""
    (_dossier() / 'results_core.json').write_text(json.dumps(ANCIENS), encoding='utf-8')
    avant = _processus_de_calcul('comparaison')
    assert client.post('/run_auto_workflow', json={'project_id': 'essai', 'config': RAPIDE}).status_code == 200
    assert _attendre(lambda: 'Jour' in lire_etat(_dossier()).get('message', ''), 200)
    assert _lire('results_core.json') != ANCIENS
    assert _processus_de_calcul('comparaison') > avant
    assert client.post('/stop_simulation/essai', json={}).status_code == 200
    assert _attendre(lambda: _lire('results_core.json') == ANCIENS, 15)
    assert _processus_de_calcul('comparaison') == avant
    assert not (_dossier() / 'results_export.json').exists()
    assert not (_dossier() / 'outputs/scenarios').exists()
    assert not (_dossier() / 'workflow_auto_pending.json').exists()
    assert lire_etat(_dossier())['status'] == 'cancelled'


@pytest.mark.parametrize('erreur, statut', [
    (pe.CalculAnnule('arrêt'), 'cancelled'),
    (pe.ProcessusInterrompu('Le calcul s\'est arrêté de façon inattendue.'), 'error'),
    (pe.ErreurTache('ValueError', 'réseau illisible'), 'error'),
])
@pytest.mark.parametrize('avec_anciens', [True, False])
def test_anciens_resultats_rendus(client, monkeypatch, erreur, statut, avec_anciens):
    if avec_anciens:
        (_dossier() / 'results_core.json').write_text(json.dumps(ANCIENS), encoding='utf-8')
    ecrire_etat(_dossier(), {'job_id': 'j', 'status': 'running'})

    def calcul_incomplet(*_a, **_k):
        for nom in workflow_tasks.FICHIERS_RESULTATS:
            (_dossier() / nom).write_text('{"incomplet": true}', encoding='utf-8')
        if statut == 'cancelled':
            ecrire_etat(_dossier(), {'job_id': 'j', 'status': 'cancelled'})
        raise erreur

    monkeypatch.setattr(workflow_tasks, 'executer_suivi', calcul_incomplet)
    workflow_tasks.executer_calcul('j', 'comparaison', 'essai', {}, etat_final=dict)
    assert lire_etat(_dossier())['status'] == statut
    assert (_dossier() / 'results_core.json').exists() is avec_anciens
    assert not avec_anciens or _lire('results_core.json') == ANCIENS
    assert not (_dossier() / 'results_export.json').exists()


def test_calcul_remplace_par_un_plus_recent(client, monkeypatch):
    """Un calcul dépassé par un autre s'arrête et n'écrit plus dans l'état du projet."""
    ecrire_etat(_dossier(), {'job_id': 'recent', 'status': 'running', 'message': 'le mien'})

    def faux(_t, _a, sur_progression, annule, delai_s):
        assert annule()
        sur_progression(50, 'tardif')
        raise pe.CalculAnnule('')

    monkeypatch.setattr(workflow_tasks, 'executer_suivi', faux)
    workflow_tasks.executer_calcul('ancien', 'comparaison', 'essai', {}, etat_final=dict)
    etat = lire_etat(_dossier())
    etat.pop('proprietaire')   # identité du processus qui calcule, ajoutée à tout état « running »
    assert etat == {'job_id': 'recent', 'status': 'running', 'message': 'le mien'}


def test_etat_jamais_lu_a_moitie(client):
    """L'état est réécrit sans cesse avec un gros contenu : la page ne le voit jamais « interrompu »."""
    fini = threading.Event()
    etat = {'job_id': 'j', 'status': 'running', 'progress': 1, 'message': 'm', 'results': ['x' * 100] * 5000}
    ecrire_etat(_dossier(), etat)

    def ecrivain():
        while not fini.is_set():
            ecrire_etat(_dossier(), etat)

    fil = threading.Thread(target=ecrivain)
    fil.start()
    try:
        fin = time.monotonic() + 3
        while time.monotonic() < fin:
            assert client.get('/simulation_status/essai').get_json()['status'] == 'running'
    finally:
        fini.set()
        fil.join()
    assert list(_dossier().glob('*.tmp')) == []
