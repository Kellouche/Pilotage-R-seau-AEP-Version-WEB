"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-24
Objet : Les derniers résultats valides restent signalés quel que soit l'état du dernier calcul, et le
        graphique « Où l'eau perd sa charge » se limite aux 8 conduites qui perdent le plus.
"""
import os
from pathlib import Path

import pytest

from web_core import etat_resultats
from web_core.etat_resultats import decrire_resultats

RACINE = Path(__file__).resolve().parents[1]


@pytest.fixture
def dossier(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(etat_resultats, '_presents_dans_le_stockage', lambda project_id: False)
    chemin = tmp_path / 'projects' / 'reseau'
    chemin.mkdir(parents=True)
    return chemin


def _ecrire(dossier, nom, instant):
    fichier = dossier / nom
    fichier.write_text('{}', encoding='utf-8')
    os.utime(fichier, (instant, instant))


def test_projet_jamais_simule(dossier):
    assert decrire_resultats('reseau', 'not_started') == {'resultats_disponibles': False, 'resultats_anterieurs': False}


@pytest.mark.parametrize('page', ['report', 'outputs'])
def test_note_et_galerie_ne_demandent_pas_des_resultats_absents(page, connecter, monkeypatch):
    """Projet jamais calculé : la page le sait, et n'appelle pas une adresse qui répondrait 404."""
    from app import app
    client = connecter(app)
    repere = 'data-sans-resultats'
    assert repere not in client.get(f'/{page}/Test').get_data(as_text=True)
    monkeypatch.setattr(etat_resultats, 'fichier_local', lambda dossier: None)
    monkeypatch.setattr(etat_resultats, '_presents_dans_le_stockage', lambda project_id: False)
    assert repere in client.get(f'/{page}/Test').get_data(as_text=True)


def test_resultats_sans_fichier_d_etat(dossier):
    _ecrire(dossier, 'results_core.json', 1000)
    assert decrire_resultats('reseau', 'not_started') == {'resultats_disponibles': True, 'resultats_anterieurs': False}


@pytest.mark.parametrize('statut', ['error', 'failed', 'cancelled', 'interrupted'])
def test_calcul_non_abouti_apres_des_resultats(dossier, statut):
    _ecrire(dossier, 'results_core.json', 1000)
    _ecrire(dossier, 'simulation_status.json', 2000)
    assert decrire_resultats('reseau', statut) == {'resultats_disponibles': True, 'resultats_anterieurs': True}


def test_ancien_etat_plus_vieux_que_les_resultats(dossier):
    _ecrire(dossier, 'simulation_status.json', 1000)
    _ecrire(dossier, 'results_core.json', 2000)
    assert decrire_resultats('reseau', 'error')['resultats_anterieurs'] is False


def test_demonstration_sans_avis(dossier):
    demo = dossier.parent / 'SC2026-Base'
    demo.mkdir()
    _ecrire(demo, 'results_core.json', 1000)
    _ecrire(demo, 'simulation_status.json', 2000)
    assert decrire_resultats('SC2026-Base', 'error') == {'resultats_disponibles': True, 'resultats_anterieurs': False}


def test_resultats_dans_le_stockage_seulement(dossier, monkeypatch):
    monkeypatch.setattr(etat_resultats, '_presents_dans_le_stockage', lambda project_id: True)
    assert decrire_resultats('reseau', 'error') == {'resultats_disponibles': True, 'resultats_anterieurs': True}


def test_stockage_injoignable_reste_inconnu(dossier, monkeypatch):
    def panne(project_id):
        raise OSError('injoignable')
    monkeypatch.setattr(etat_resultats, '_presents_dans_le_stockage', panne)
    assert decrire_resultats('reseau', 'not_started')['resultats_disponibles'] is None
