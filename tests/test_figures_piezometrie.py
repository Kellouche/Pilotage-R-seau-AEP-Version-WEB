"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-25
Objet : Ligne piézométrique de publication : trajet lu dans le modèle et les séries du calcul, figure écrite avec une pompe,
        une pression insuffisante ou négative, et sans seuil.
"""

from pathlib import Path

import pytest

from core.figures_piezometrie import figure_piezometrie, heure, trajet_a_publier

MODELE = """[JUNCTIONS]
J1 95 0
J2 110 5
J3 112 5
[RESERVOIRS]
R1 100
[PIPES]
C1 R1 J1 10 300 130 0 Open
C2 J2 J3 1500 150 130 0 Open
[PUMPS]
PO J1 J2 HEAD 1
[COORDINATES]
R1 0 0
J1 1 0
J2 2 0
J3 3 0
[OPTIONS]
Units LPS
[END]
"""
SIM = {'time_hours': [0, 1], 'link_velocity_ts': {'C1': [1, 1], 'C2': [1, 1], 'PO': [0, 0]},
       'node_pressure_ts': {'R1': [0, 0], 'J1': [4, 4], 'J2': [40, 38], 'J3': [22, 14]}}
OUVRAGES = {'pompes': [{'id': 'PO', 'plages': [[0, 1, 1]]}]}


@pytest.fixture
def modele(tmp_path):
    fichier = tmp_path / 'm.inp'
    fichier.write_text(MODELE, encoding='utf-8')
    return fichier


def test_trajet_a_publier(modele):
    trajet, exclus = trajet_a_publier(modele, SIM, ['J1'], OUVRAGES)
    assert exclus == {'J1'} and (trajet['source'], trajet['cible'], trajet['heure']) == ('R1', 'J3', 1)
    assert [p['charge'] for p in trajet['points']] == [100, 99, 148, 126]
    # Bâche : son niveau d'eau n'est pas l'altitude du terrain.
    assert [p['terrain'] for p in trajet['points']] == [None, 95, 110, 112]
    # Une altitude douteuse n'est pas le point le plus défavorable.
    assert trajet_a_publier(modele, SIM, ['J1'], OUVRAGES, ['J3'])[0]['cible'] == 'J2'


@pytest.mark.parametrize('seuils', [{'pression_min': 20, 'pression_max': 70}, {'pression_min': None, 'pression_max': None}])
def test_figure_ecrite(modele, tmp_path, seuils):
    trajet, exclus = trajet_a_publier(modele, SIM, ['J1'], OUVRAGES)
    trajet['points'][1]['pression'] = -3.0   # aspiration en pression négative : note ajoutée, figure toujours écrite
    sortie = figure_piezometrie(trajet, seuils, tmp_path / 'p.png', exclus=exclus)
    assert Path(sortie).stat().st_size > 10_000


def test_heure():
    assert [heure(h) for h in (0, 9, 21.75)] == ['0 h', '9 h', '21 h 45']
