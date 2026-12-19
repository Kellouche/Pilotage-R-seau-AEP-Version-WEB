"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Test de la génération des sorties graphiques horaires : les figures d'enveloppe, de nœud
        critique, de carte des durées et de vitesses (enveloppe, classes, linéaire) sont bien
        produites, et les anciennes courbes « pressure_time_series » / « velocity_time_series »
        ne le sont plus.
"""

from pathlib import Path

import pytest

from core import figures_horaires
from core.high_res_output import generate_high_res_outputs

SEUILS = {"seuil": 25.0, "seuil_max": 60.0, "seuil_vitesse_min": 0.5, "seuil_vitesse_max": 1.5}


def _sim():
    return {
        "time_hours": [0.0, 1.0, 2.0, 3.0],
        "node_pressure_ts": {"J1": [20.0, 18.0, 22.0, 21.0], "J2": [26.0, 24.0, 27.0, 25.0]},
        "link_velocity_ts": {"P1": [0.1, 0.2, 0.3, 0.2], "P2": [1.2, 1.6, 1.4, 1.1]},
        "source_node_ids": ["R1"],
        "node_pressure_stats": {"J1": {"avg": 20.25}, "J2": {"avg": 25.5}},
    }


def test_generation_des_figures_horaires(tmp_path, monkeypatch):
    geometrie = {
        "node_coords": {"R1": (0.0, 0.0), "J1": (100.0, 0.0), "J2": (200.0, 50.0)},
        "node_types": {"R1": "reservoir", "J1": "junction", "J2": "junction"},
        "segments": [
            {"id": "P1", "from": "R1", "to": "J1", "length_m": 100.0},
            {"id": "P2", "from": "J1", "to": "J2", "length_m": 150.0},
        ],
        "link_types": {"P1": "pipe", "P2": "pipe"},
        "link_diameters": {"P1": 200.0, "P2": 150.0},
        "link_lengths": {"P1": 100.0, "P2": 150.0},
    }
    monkeypatch.setattr(figures_horaires, "geometrie_reseau", lambda inp: geometrie)
    inp = tmp_path / "x.inp"
    inp.write_text(
        "[OPTIONS]\n UNITS CMH\n"
        "[PATTERNS]\n 1 1.0\n 1 1.2\n"
        "[DEMANDS]\n J1 10\n",
        encoding="utf-8",
    )
    resultat = generate_high_res_outputs(
        "projet-test", _sim(), str(tmp_path / "sorties"),
        {"params_used": SEUILS, "inp_path": str(inp), "genererGraphiquesHauteResolution": True},
    )
    noms = {Path(f).name for f in resultat["generated_files"]}
    attendus = (
        "pressions_enveloppe.png",
        "pression_noeud_defavorable.png",
        "carte_heures_sous_seuil.png",
        "vitesses_enveloppe.png",
        "vitesses_carte_classes.png",
        "vitesses_lineaire_classes.png",
    )
    for attendu in attendus:
        assert attendu in noms, f"figure manquante : {attendu}"
    assert not any("pressure_time_series" in n or "velocity_time_series" in n for n in noms)
    dossier = tmp_path / "sorties" / "graphiques_300_dpi"
    for attendu in attendus:
        assert (dossier / attendu).stat().st_size > 0
