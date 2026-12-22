"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-22
Objet : Les derniers résultats valides restent signalés quel que soit l'état du dernier calcul, et le
        graphique « Où l'eau perd sa charge » se limite aux 8 conduites qui perdent le plus.
"""
import json
import os
import shutil
import subprocess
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


@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_pertes_limitees_a_huit_conduites():
    script = f"""
global.window = {{}};
require({json.dumps(str(RACINE / 'static' / 'js' / 'hp-analyse.js'))});
require({json.dumps(str(RACINE / 'static' / 'js' / 'hp-analyse-cartes.js'))});
require({json.dumps(str(RACINE / 'static' / 'js' / 'hp-resultats-donnees.js'))});
""" + """
const seg = n => Array.from({ length: n }, (_, i) => ({ pipe_id: 'C' + i, head_loss_m: i }));
const chemins = {
    N1: { bottleneck_pipe: 'C11', total_head_loss_m: 66, segments: seg(12) },
    N2: { bottleneck_pipe: 'C11', total_head_loss_m: 10, segments: seg(5) }
};
const d = window.HPResultatsDonnees.deriver({ simulation: { critical_paths_analysis: chemins } }, { nodes: [], links: [] }, window.HPAnalyse, [['immediat_0_24h', 'I', 'Immédiat']]);
const vide = window.HPResultatsDonnees.deriver({}, { nodes: [], links: [] }, window.HPAnalyse, [['immediat_0_24h', 'I', 'Immédiat']]);
console.log(JSON.stringify({ p: d.pertesConduites, pp: d.pertePrincipale, vide: vide.pertesConduites, ppVide: vide.pertePrincipale }));
"""
    sortie = subprocess.run(['node', '-e', script], check=True, capture_output=True, text=True, encoding='utf-8', timeout=30)
    r = json.loads(sortie.stdout)
    assert [p['id'] for p in r['p']] == ['C11', 'C10', 'C9', 'C8', 'C7', 'C6', 'C5', 'C4']
    assert r['p'][0] == {'id': 'C11', 'perte': 11, 'chemins': 1, 'goulot': True}
    assert r['p'][-1]['chemins'] == 2
    assert r['pp']['id'] == 'C11' and r['pp']['part'] == pytest.approx(11 / 66)
    assert r['vide'] == [] and r['ppVide'] is None
