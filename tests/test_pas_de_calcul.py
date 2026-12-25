"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-25
Objet : Pas de calcul affiné quand des réservoirs voisins oscillent sans raison physique (ADR 0013), instants gardés (ADR 0025).
"""

import numpy as np
import pytest

from core.calage_terrain import ModeleTerrain
from core.epanet_interface import calculer_series, charger_reseau, lancer_simulation, restitution_du_modele
from core.future_network import build_future_inp
from core.modele_inp import inp_avec_pas
from core.pas_de_calcul import _alternances, etudier_pas
from web_core.config_simulation import construire_config

SANS_DONNEES = {'mesures': [], 'consommateurs': [], 'profil': [], 'caler': False}
# Deux cuves voisines, reliées par une conduite courte : au pas d'une heure, elles se vident l'une dans l'autre.
VOISINES = """[JUNCTIONS]
 N1 10 5
[RESERVOIRS]
 R1 60
[TANKS]
 T1 40 6 0 12 8 0
 T2 40 4 0 12 8 0
[PIPES]
 C1 R1 N1 3000 150 130 0 Open
 C2 N1 T1 500 150 130 0 Open
 C3 T1 T2 12 150 130 0 Open
[PATTERNS]
 1 0.5 1.5
[TIMES]
 Duration 24:00
 Hydraulic Timestep 1:00
 Pattern Timestep 6:00
 Report Timestep 1:00
[OPTIONS]
 Units LPS
 Headloss H-W
[END]
"""
# Une petite cuve remplie et vidée par une pompe : les cycles sont réels à tous les pas.
CYCLES = """[JUNCTIONS]
 N0 10 0
 N1 10 10
[RESERVOIRS]
 R1 10
[TANKS]
 T1 40 2 0 5 3 0
[PIPES]
 C1 R1 N0 10 300 130 0 Open
 C2 N1 T1 100 200 130 0 Open
[PUMPS]
 P1 N0 N1 HEAD 1
[CURVES]
 1 20 45
[CONTROLS]
 LINK P1 OPEN IF NODE T1 BELOW 1
 LINK P1 CLOSED IF NODE T1 ABOVE 3
[TIMES]
 Duration 24:00
 Hydraulic Timestep 1:00
 Report Timestep 1:00
[OPTIONS]
 Units LPS
 Headloss H-W
[END]
"""


@pytest.fixture
def modele(tmp_path):
    def ecrire(contenu):
        chemin = tmp_path / 'reseau.inp'
        chemin.write_text(contenu, encoding='utf-8')
        return chemin
    return ecrire


def test_reservoirs_voisins_affinent_le_pas(modele):
    etude = etudier_pas(modele(VOISINES))
    assert etude['reservoirs'] == ['T1', 'T2'] and etude['modele_s'] == 3600
    assert etude['pas_s'] < 3600 and etude['stable'] and not etude['impose']


@pytest.mark.parametrize('contenu', [CYCLES, VOISINES.replace(' C3 T1 T2 12 150', ' C3 T1 T2 9000 50'),
                                     VOISINES.replace('Duration 24:00', 'Duration 0')])
def test_reseau_sans_oscillation_garde_son_pas(modele, contenu):
    inp = modele(contenu)
    with ModeleTerrain(inp, dict(SANS_DONNEES)) as calcul:
        assert calcul.pas == {'modele_s': 3600, 'pas_s': 3600, 'impose': False, 'reservoirs': [], 'stable': True}
        assert calcul.chemin == str(inp)   # aucune copie : résultats strictement inchangés


def test_les_cycles_de_pompe_alternent_reellement(modele):
    """Le cas précédent serait sans valeur si la cuve ne montait et ne descendait pas."""
    wn = charger_reseau(str(modele(CYCLES)))
    try:
        niveaux = calculer_series(wn, ['Head'])[0].Head[:, int(wn.getNodeTankIndex()[0]) - 1]
    finally:
        wn.unload()
    assert _alternances(niveaux) >= 4


def test_pas_impose_respecte_et_signale(modele):
    inp = modele(VOISINES)
    with ModeleTerrain(inp, dict(SANS_DONNEES), pas_s=3600) as calcul:
        assert calcul.pas['pas_s'] == 3600 and calcul.pas['impose']
        assert calcul.pas['reservoirs'] == ['T1', 'T2'] and not calcul.pas['stable']
    with ModeleTerrain(inp, dict(SANS_DONNEES), pas_s=1800) as calcul:
        wn = charger_reseau(calcul.chemin)
        try:
            assert int(wn.getTimeHydraulicStep()) == 1800
        finally:
            wn.unload()


def test_series_espacees_identiques_au_calcul_complet(modele):
    """Tous les pas sont calculés ; seuls les quarts d'heure sont gardés, avec les valeurs exactes d'EPyT."""
    origine = modele(VOISINES)
    texte = origine.read_text(encoding='utf-8')
    grandeurs = ['Pressure', 'Demand', 'Head', 'DemandDeficit', 'DemandRequested', 'DemandDelivered', 'Flow', 'Velocity']
    with ModeleTerrain(origine, dict(SANS_DONNEES)) as calcul:
        assert restitution_du_modele(calcul.chemin) == 900
        wn = charger_reseau(calcul.chemin)
        try:
            heures = lancer_simulation(wn)['time']['hours']
            espacees, _ = calculer_series(wn, grandeurs)
            wn.hp_restitution_s = 0
            completes, _ = calculer_series(wn, grandeurs)
        finally:
            wn.unload()
    assert heures == [i / 4 for i in range(97)]
    assert len(completes.Time) > 97
    rangs = np.flatnonzero(np.isin(completes.Time, espacees.Time))
    for grandeur in grandeurs:
        assert np.array_equal(getattr(espacees, grandeur), getattr(completes, grandeur)[rangs]), grandeur
    assert origine.read_text(encoding='utf-8') == texte


@pytest.mark.parametrize('pas, pas_s, instants', [('0:01', 60, 97), ('0:10', 600, 97), ('0:15', 900, 97), ('1:00', 3600, 25)])
def test_un_instant_par_quart_d_heure_pour_un_modele_au_pas_fin(modele, pas, pas_s, instants):
    """Le pas de l'auteur est calculé en entier ; en dessous du quart d'heure, tous ses instants ne sont pas gardés (ADR 0025)."""
    inp = modele(CYCLES.replace('Hydraulic Timestep 1:00', f'Hydraulic Timestep {pas}'))
    with ModeleTerrain(inp, dict(SANS_DONNEES)) as calcul:
        wn = charger_reseau(calcul.chemin)
        try:
            assert calcul.pas['pas_s'] == pas_s and int(wn.getTimeHydraulicStep()) == pas_s
            heures = lancer_simulation(wn)['time']['hours']
        finally:
            wn.unload()
    if pas_s < 900:
        assert heures == [i / 4 for i in range(instants)]
    else:
        assert len(heures) >= instants


def test_reseau_futur_garde_le_pas_affine(modele, tmp_path):
    with ModeleTerrain(modele(VOISINES), dict(SANS_DONNEES)) as calcul:
        futur = build_future_inp(calcul.chemin, tmp_path / 'futur.inp', None, 'onoff', 1, {}, 20, 70)['future_inp_path']
        wn = charger_reseau(futur)
        try:
            assert int(wn.getTimeHydraulicStep()) == calcul.pas['pas_s']
            assert len(lancer_simulation(wn)['time']['hours']) == 97
        finally:
            wn.unload()


def test_pas_ecrit_une_seule_fois(modele):
    from pathlib import Path
    premier = inp_avec_pas(modele(VOISINES), 300, 900)
    second = inp_avec_pas(premier, 60, 900)
    try:
        texte = Path(second).read_text(encoding='utf-8').upper()
        assert [texte.count(m) for m in ('HYDRAULIC TIMESTEP', 'REPORT TIMESTEP', 'HP_RESTITUTION_S')] == [1, 1, 1]
        assert 'HYDRAULIC TIMESTEP 0:01:00' in texte and 'PATTERN TIMESTEP 6:00' in texte
    finally:
        Path(premier).unlink()
        Path(second).unlink()


def test_reglage_automatique_par_defaut():
    assert [construire_config({'timeStep': v})['time_step_s'] for v in (0, 1, 0.25, 0.0833, None)] == [0, 3600, 900, 300, 0]
