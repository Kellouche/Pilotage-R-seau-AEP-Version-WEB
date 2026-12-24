"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-24
Objet : Résultats publiés dans l'espace de l'organisation avant l'annonce de la fin du calcul : la page
        ne doit jamais ouvrir le résultat du calcul précédent (simulation simple et comparaison).
"""

import json
from pathlib import Path

import pytest
from test_simulation_isolee import _creer_projet, espace  # noqa: F401

from core.etat_calcul import ecrire_etat, lire_etat
from core.project_manager_saas import ProjectManagerSaaS
from core.publication_resultats import organisation_du_projet, publier_annexes, publier_resultats
from core.storage import LocalStore
from core.tasks import simulation_tasks, workflow_tasks

PRECEDENT = {'summary': {'calcul': 'precedent'}, 'project_info': {}}
NOUVEAU = {'summary': {'calcul': 'nouveau'}, 'project_info': {}}


@pytest.fixture
def projet(espace, monkeypatch):  # noqa: F811
    """(travail, dossier local, lecture de la copie de l'organisation), copie au calcul précédent."""
    job, _ = _creer_projet(espace, 'essai')
    gestionnaire = ProjectManagerSaaS(LocalStore(espace[0] / 'artefacts'))
    monkeypatch.setattr('core.publication_resultats.get_project_manager_saas', lambda: gestionnaire)
    org = organisation_du_projet('essai')
    for nom in ('results_core.json', 'results_export.json'):
        gestionnaire.put_project_artifact(org, 'essai', nom, json.dumps(PRECEDENT).encode())

    def lire(nom='results_core.json'):
        return json.loads(gestionnaire.get_project_artifact(org, 'essai', nom))['summary']['calcul']

    lire.existe = lambda nom: gestionnaire.artifact_exists(org, 'essai', nom)
    lire.gestionnaire = gestionnaire
    return job, Path('projects/essai'), lire


def _calcul(dossier):
    def faux(*_a, **_k):
        for nom in ('results_core.json', 'results_export.json'):
            (dossier / nom).write_text(json.dumps(NOUVEAU), encoding='utf-8')
        return {}
    return faux


def test_comparaison_publiee_avant_l_annonce_de_sa_fin(projet, monkeypatch):
    _, dossier, lire = projet
    vus, vrai = [], workflow_tasks.ecrire_etat

    def espion(chemin, etat):
        vus.append((etat['status'], lire(), lire('results_export.json')))
        vrai(chemin, etat)

    monkeypatch.setattr(workflow_tasks, 'ecrire_etat', espion)
    monkeypatch.setattr(workflow_tasks, 'executer_suivi', _calcul(dossier))
    ecrire_etat(dossier, {'job_id': 'j', 'status': 'running'})
    workflow_tasks.executer_calcul('j', 'comparaison', 'essai', {}, lambda _r: {'status': 'awaiting_confirmation'})
    assert vus == [('awaiting_confirmation', 'nouveau', 'nouveau')]


def test_simulation_publiee_avant_l_annonce_de_sa_fin(projet, monkeypatch):
    job, dossier, lire = projet
    vus, vrai = [], simulation_tasks.update_job_progress

    def espion(**etat):
        vus.append((etat['status'], lire()))
        return vrai(**etat)

    monkeypatch.setattr(simulation_tasks, 'update_job_progress', espion)
    monkeypatch.setattr(simulation_tasks, 'executer_suivi', _calcul(dossier))
    simulation_tasks.execute_simulation_task(job, 'essai', 'essai.inp')
    assert vus == [('running', 'precedent'), ('completed', 'nouveau')]


def test_copie_impossible_signalee_et_resultats_rendus(projet, monkeypatch):
    _, dossier, lire = projet
    avant = (dossier / 'results_core.json').read_bytes()

    def panne(*_a, **_k):
        raise OSError('stockage indisponible')

    monkeypatch.setattr(lire.gestionnaire, 'put_project_artifact', panne)
    monkeypatch.setattr(workflow_tasks, 'executer_suivi', _calcul(dossier))
    ecrire_etat(dossier, {'job_id': 'j', 'status': 'running'})
    workflow_tasks.executer_calcul('j', 'comparaison', 'essai', {}, dict)
    etat = lire_etat(dossier)
    assert etat['status'] == 'error' and 'stockage indisponible' in etat['message']
    assert (dossier / 'results_core.json').read_bytes() == avant


def test_series_d_un_autre_calcul_retirees(projet):
    _, dossier, lire = projet
    (dossier / 'results_core.json').write_text(json.dumps(NOUVEAU), encoding='utf-8')
    assert publier_resultats('essai', dossier) is True
    assert lire() == 'nouveau' and not lire.existe('results_export.json')


def test_projet_sans_organisation_reste_local(espace):  # noqa: F811
    assert publier_resultats('inconnu', Path('projects/inconnu')) is False


def test_les_sorties_d_une_source_disparue_sont_retirees(projet):
    """La galerie lit la copie de l'organisation : une source absente du calcul n'y laisse aucune figure."""
    _, dossier, lire = projet
    profils, org = 'outputs/courbes/pression_vitesse/', organisation_du_projet('essai')
    anciennes = [profils + 'profil_pdc_ensemble_R-3.png', profils + 'profils_chute_pression_source_R-3.csv',
                 'outputs/cartes/branches_critiques_essai_source_R-3.png', 'outputs/cartes/carte_profils_chute_pression_R-3.png']
    gardees = ['outputs/reseaux_futurs/futur.inp', 'outputs/cartes/branches_critiques_essai_ensemble.png', 'data/essai.inp']
    for chemin in anciennes + gardees:
        lire.gestionnaire.put_project_artifact(org, 'essai', chemin, b'ancien')

    (dossier / profils).mkdir(parents=True)
    publier_annexes('essai', dossier)   # calcul sans profils : rien ne prouve que ces figures sont périmées
    assert all(lire.existe(c) for c in anciennes + gardees)

    for nom in ('profils_chute_pression_ensemble.csv', 'profil_pdc_ensemble_T-13.png'):
        (dossier / profils / nom).write_bytes(b'nouveau')
    publier_annexes('essai', dossier)
    assert not any(lire.existe(c) for c in anciennes)
    assert all(lire.existe(c) for c in gardees + [profils + 'profil_pdc_ensemble_T-13.png'])
