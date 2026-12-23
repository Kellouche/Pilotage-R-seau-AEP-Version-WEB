"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Ouverture d'un réseau EPANET (core/epanet_interface.py) : copie privée du modèle, calculs
        simultanés du même fichier, et échec franc quand EPANET signale une erreur de calcul.
"""

import os
import subprocess
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace

import pytest

import core.epanet_interface as ei
import web_core.web_simulation_pipeline as pipeline

RACINE = Path(__file__).resolve().parents[1]
MODELE = """[JUNCTIONS]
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
[END]
"""
BOUCLE = """
import sys
from core.epanet_interface import charger_reseau, lancer_simulation
for _ in range(15):
    wn = charger_reseau(sys.argv[1])
    r = lancer_simulation(wn)
    wn.unload()
    assert len(r['time']['hours']) == 5, r['time']
"""


@pytest.fixture
def modele(tmp_path):
    chemin = tmp_path / 'reseau.inp'
    chemin.write_text(MODELE, encoding='utf-8')
    return chemin


class FauxReseau:
    """Réseau dont chaque calcul émet les avertissements prévus, comme EPyT."""

    def __init__(self, *messages):
        self.messages, self.appels = list(messages), 0

    def getComputedHydraulicTimeSeries(self, grandeurs):
        self.appels += 1
        message = self.messages.pop(0) if self.messages else None
        if message:
            warnings.warn(message, stacklevel=1)
        return SimpleNamespace(Time=[0])


def test_le_dossier_du_modele_reste_intact(modele):
    wn = ei.charger_reseau(str(modele))
    copie = Path(wn.InputFile)
    assert [f.name for f in modele.parent.iterdir()] == ['reseau.inp']
    assert copie.name == 'reseau.inp' and copie.parent != modele.parent
    wn.unload()
    assert not copie.parent.exists()
    assert modele.read_text(encoding='utf-8') == MODELE


def test_section_proprietaire_retiree_de_la_copie_seulement(modele):
    modele.write_text('[VSD_PUMPS]\n X 1\n' + MODELE, encoding='utf-8')
    wn = ei.charger_reseau(str(modele))
    try:
        assert '[VSD_PUMPS]' not in Path(wn.InputFile).read_text(encoding='utf-8')
        assert '[VSD_PUMPS]' in modele.read_text(encoding='utf-8')
    finally:
        wn.unload()


def test_calculs_simultanes_du_meme_fichier(modele):
    env = {**os.environ, 'PYTHONPATH': str(RACINE), 'OPENBLAS_NUM_THREADS': '1'}
    taches = [subprocess.Popen([sys.executable, '-c', BOUCLE, str(modele)], cwd=RACINE, env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) for _ in range(3)]
    erreurs = [t.communicate(timeout=120)[1].decode('utf-8', 'replace') for t in taches]
    assert [t.returncode for t in taches] == [0, 0, 0], erreurs


def test_erreur_de_fichier_passagere_reessayee(monkeypatch):
    monkeypatch.setattr(ei.time, 'sleep', lambda s: None)
    wn = FauxReseau('Error 305: cannot open hydraulics file')
    _, messages = ei.calculer_series(wn, ['Pressure'])
    assert wn.appels == 2 and messages == []


@pytest.mark.parametrize('message, appels', [
    ('Error 305: cannot open hydraulics file', ei.ESSAIS_CALCUL),
    ('Error 110: cannot solve network hydraulic equations', 1),
])
def test_erreur_epanet_arrete_le_calcul(monkeypatch, message, appels):
    monkeypatch.setattr(ei.time, 'sleep', lambda s: None)
    wn = FauxReseau(*[message] * 5)
    with pytest.raises(ei.ErreurCalculEpanet, match=message[:9]):
        ei.calculer_series(wn, ['Pressure'])
    assert wn.appels == appels


def test_noeud_non_relie_refuse_avec_sa_cause(modele):
    modele.write_text(MODELE.replace(' P2 J1 J2 500 80 100 0 Open\n', ''), encoding='utf-8')
    wn = ei.charger_reseau(str(modele))
    try:
        with pytest.raises(ei.ErreurCalculEpanet, match='Error 233'):
            ei.lancer_simulation(wn)
    finally:
        wn.unload()


def test_avertissement_hydraulique_conserve():
    wn = FauxReseau('WARNING: System has negative pressures.')
    assert ei.calculer_series(wn, ['Pressure'])[1] == ['WARNING: System has negative pressures.']


def test_instantane_ne_masque_pas_l_erreur(monkeypatch, modele):
    def echec(wn):
        raise ei.ErreurCalculEpanet('Error 305')
    monkeypatch.setattr(pipeline, 'lancer_simulation', echec)
    with pytest.raises(ei.ErreurCalculEpanet):
        pipeline._safe_epanet_snapshot(str(modele))
