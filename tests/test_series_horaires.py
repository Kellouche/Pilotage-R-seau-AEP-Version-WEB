"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Tests de la sélection des séries horaires et de la lecture des seuils du projet.
"""

from core.series_horaires import (
    selectionner_conduites_defavorables,
    selectionner_noeuds_defavorables,
    seuils_projet,
)


def test_seuils_projet_lus_dans_params_used():
    seuils = seuils_projet({
        "seuil": 25.0,
        "seuil_max": 60.0,
        "seuil_vitesse_min": 0.5,
        "seuil_vitesse_max": 1.5,
    })
    assert seuils == {
        "pression_min": 25.0,
        "pression_max": 60.0,
        "vitesse_min": 0.5,
        "vitesse_max": 1.5,
    }


def test_seuils_absents_restent_none():
    assert seuils_projet(None) == {
        "pression_min": None,
        "pression_max": None,
        "vitesse_min": None,
        "vitesse_max": None,
    }
    assert seuils_projet({"seuil": "indisponible"})["pression_min"] is None


def test_noeuds_tries_par_pression_minimale():
    series = {
        "A": [10.0, 30.0],
        "B": [5.0, 8.0],
        "C": [20.0, 20.0],
        "wNode_1": [0.0, 0.0],
    }
    assert selectionner_noeuds_defavorables(series) == ["wNode_1", "B", "A", "C"]
    assert selectionner_noeuds_defavorables(series, exclure=["wNode_1"]) == ["B", "A", "C"]
    assert selectionner_noeuds_defavorables(series, limite=2) == ["wNode_1", "B"]


def test_conduites_triees_par_vitesse_maximale():
    series = {
        "L1": [0.5, 1.0],
        "L2": [-2.5, 0.2],
        "L3": [1.2, 1.1],
        "L4": [],
    }
    assert selectionner_conduites_defavorables(series) == ["L2", "L3", "L1"]
    assert selectionner_conduites_defavorables(series, limite=1) == ["L2"]
