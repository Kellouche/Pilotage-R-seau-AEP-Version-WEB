"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Tests de la préparation des démonstrations de l'image Docker : modèle absent ignoré, état écrit
        après relecture des résultats, échec signalé, et règles .dockerignore. Aucun calcul EPANET réel.
"""

import json
from pathlib import Path

import pytest

from core.acces_projet import PROJETS_DEMONSTRATION
from core.demonstrations import CATALOGUE_DEMONSTRATIONS
from scripts import preparer_demonstrations as script

RACINE = Path(__file__).resolve().parents[1]


@pytest.fixture
def projets(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    dossier = tmp_path / 'projects'
    dossier.mkdir()
    return dossier


def _modele(projets, demo_id):
    data = projets / demo_id / 'data'
    data.mkdir(parents=True)
    (data / CATALOGUE_DEMONSTRATIONS[demo_id]['fichier']).write_text('[END]\n', encoding='utf-8')


def _calcul_simule(appels, resultats):
    def executer(tache, arguments, **_):
        appels.append((tache, arguments))
        cible = Path('projects') / arguments['project_id'] / 'results_core.json'
        cible.write_text(json.dumps(resultats), encoding='utf-8')
    return executer


def test_sans_modele_rien_n_est_calcule(projets, monkeypatch):
    appels = []
    monkeypatch.setattr(script, 'executer_suivi', _calcul_simule(appels, {}))
    assert script.preparer() == 0
    assert appels == []


def test_seules_les_demonstrations_presentes_sont_calculees(projets, monkeypatch):
    _modele(projets, 'SC2026-Base')
    appels = []
    monkeypatch.setattr(script, 'executer_suivi', _calcul_simule(appels, {'summary': {'overall_status': 'CONFORME'}}))
    assert script.preparer() == 0
    assert [(t, a['project_id'], a['inp_path']) for t, a in appels] == [
        ('simulation', 'SC2026-Base', 'projects/SC2026-Base/data/SC2026-Base.inp')]
    etat = json.loads((projets / 'SC2026-Base' / 'simulation_status.json').read_text(encoding='utf-8'))
    assert etat['status'] == 'completed'


def test_un_echec_arrete_la_construction(projets, monkeypatch):
    _modele(projets, 'SC2026-Base')

    def echouer(*_, **__):
        raise RuntimeError('panne')
    monkeypatch.setattr(script, 'executer_suivi', echouer)
    assert script.preparer() == 1
    assert not (projets / 'SC2026-Base' / 'simulation_status.json').exists()


def test_des_resultats_sans_synthese_sont_un_echec(projets, monkeypatch):
    _modele(projets, 'SC2026-Base')
    monkeypatch.setattr(script, 'executer_suivi', _calcul_simule([], {'project_info': {}}))
    assert script.preparer() == 1


def test_dockerignore_livre_les_modeles_et_garde_les_secrets_dehors():
    lignes = (RACINE / '.dockerignore').read_text(encoding='utf-8').splitlines()
    assert 'projects/*' in lignes
    admis = {ligne for ligne in lignes if ligne.startswith('!projects/') and ligne.endswith('.inp')}
    assert admis == {f"!projects/{d}/data/{CATALOGUE_DEMONSTRATIONS[d]['fichier']}" for d in PROJETS_DEMONSTRATION}
    for secret in ('.env', '**/*.db', 'config/comptes_test_local.json', 'uploads/'):
        assert secret in lignes
