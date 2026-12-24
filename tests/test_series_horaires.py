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


def test_point_sans_abonne_defavorable_seulement_si_negatif():
    series = {"abonne": [25.0], "aspiration": [2.0], "negatif": [-3.0], "quasi_nul": [-0.01]}
    sans = ["aspiration", "negatif", "quasi_nul"]
    assert selectionner_noeuds_defavorables(series, sans_abonne=sans) == ["negatif", "abonne"]


def test_calcul_ancien_les_roles_sont_lus_dans_le_modele(tmp_path):
    """Sans listes enregistrées, un réservoir ne doit être ni compté comme desservi ni le plus défavorable."""
    from core.figures_demande import _contenu_figure
    from core.inp_parser import completer_roles
    inp = tmp_path / "m.inp"
    inp.write_text("[JUNCTIONS]\n J1 10 5\n J2 10 0\n\n[RESERVOIRS]\n R1 50\n\n[TANKS]\n T1 40 1 0 5 10 0\n\n"
                   "[OPTIONS]\n Units LPS\n\n[END]\n", encoding="utf-8")
    series = {"R1": [0, 0], "T1": [1, 1], "J1": [25, 18], "J2": [5, 6]}
    ancien = {"time_hours": [0, 1], "node_pressure_ts": series,
              "node_pressure_stats": {n: {"min": min(v)} for n, v in series.items()}}
    sim = completer_roles(ancien, inp)
    assert set(sim["source_node_ids"]) == {"R1", "T1"} and sim["sans_abonne_ids"] == ["J2"]
    assert "source_node_ids" not in ancien
    assert _contenu_figure("pressure_time_series", sim, {})["labels"] == ["J1"]
    assert _contenu_figure("statistiques_pression", sim, {})["y_data"][1] == [18]
    enregistre = completer_roles({"source_node_ids": ["X"], "sans_abonne_ids": []}, inp)
    assert (enregistre["source_node_ids"], enregistre["sans_abonne_ids"]) == (["X"], [])
    assert completer_roles({}, None) == {"source_node_ids": [], "sans_abonne_ids": []}


def test_csv_par_jonction_ne_juge_que_les_noeuds_desservis(tmp_path):
    from core.csv_curve_exporter import export_all_curves_from_simulation
    moyennes = {"R1": 0, "J1": 18, "J2": 90, "P1": 90, "P2": -4}
    sorties = export_all_curves_from_simulation(tmp_path, {
        "node_pressure_stats": {n: {"avg": v} for n, v in moyennes.items()},
        "source_node_ids": ["R1"], "sans_abonne_ids": ["P1", "P2"]})
    texte = open(sorties["comparatif_pression_jonctions"], encoding="utf-8-sig").read().replace(",", ";")
    statuts = {ligne.split(";")[0]: ligne.split(";")[-1] for ligne in texte.splitlines() if ligne.count(";") >= 3}
    assert {n: statuts.get(n) for n in moyennes} == {
        "R1": None, "J1": "SOUS_PRESSION", "J2": "SUR_PRESSION", "P1": "SANS_ABONNE", "P2": "PRESSION_NEGATIVE"}
