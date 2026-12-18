"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Tests des figures horaires de publication : durées hors plage (dont régime permanent),
        écriture des figures d'enveloppe, de nœud défavorable et de carte des durées.
"""

from pathlib import Path

from core.figures_horaires import (
    durees_hors_plage,
    enveloppe_horaire,
    figure_carte_durees,
    figure_enveloppe,
    figure_noeud_defavorable,
)


def test_durees_hors_plage_et_regime_permanent():
    series = {"A": [10.0, 30.0, 20.0], "B": [5.0]}
    heures = [0.0, 1.0, 2.0]
    durees = durees_hors_plage(series, heures, seuil_min=15.0, seuil_max=25.0)
    assert durees["A"]["sous"] == 1.0
    assert durees["A"]["dessus"] == 1.0
    assert durees["A"]["min"] == 10.0 and durees["A"]["max"] == 30.0
    # Un instant unique n'a pas de durée mesurable : None, jamais 0.
    assert durees["B"]["sous"] is None and durees["B"]["dessus"] is None


def test_figures_enveloppe_et_noeud_defavorable(tmp_path):
    sim = {
        "time_hours": [0.0, 1.0, 2.0, 3.0],
        "node_pressure_ts": {
            "A": [10.0, 30.0, 20.0, 12.0],
            "B": [12.0, 18.0, 22.0, 14.0],
        },
    }
    seuils = {"pression_min": 15.0, "pression_max": 25.0}
    enveloppe = figure_enveloppe(sim, seuils, tmp_path / "enveloppe.png")
    noeud = figure_noeud_defavorable(sim, seuils, tmp_path / "noeud.png", element="A")
    for chemin in (enveloppe, noeud):
        assert Path(chemin).exists() and Path(chemin).stat().st_size > 0
    # Un instant unique : régime permanent, la figure est produite sans erreur.
    permanent = figure_enveloppe(
        {"time_hours": [0.0], "node_pressure_ts": {"A": [18.0], "B": [22.0]}},
        seuils, tmp_path / "permanent.png",
    )
    assert Path(permanent).exists()


def test_enveloppe_un_instant():
    env = enveloppe_horaire({"A": [18.0], "B": [22.0]}, [0.0], 15.0, 25.0)
    point = env["points"][0]
    assert point["min"] == 18.0 and point["med"] == 20.0 and point["max"] == 22.0
    assert point["p10"] == 18.4 and point["p90"] == 21.6
    assert point["hors"] == 0 and env["heure_critique"] == 0.0


def test_carte_des_durees(tmp_path):
    geometrie = {
        "node_coords": {"J1": (0.0, 0.0), "J2": (100.0, 0.0), "R1": (-50.0, 0.0)},
        "node_types": {"J1": "junction", "J2": "junction", "R1": "reservoir"},
        "segments": [
            {"id": "P1", "from": "R1", "to": "J1", "length_m": 50.0},
            {"id": "P2", "from": "J1", "to": "J2", "length_m": 100.0},
        ],
    }
    durees = {
        "J1": {"sous": 2.0, "dessus": 0.0, "min": 10.0, "max": 20.0},
        "J2": {"sous": 12.0, "dessus": 3.0, "min": 5.0, "max": 30.0},
    }
    chemin = figure_carte_durees(durees, geometrie, {"pression_min": 15.0, "pression_max": 25.0},
                                tmp_path / "carte.png", total=24.0)
    assert Path(chemin).exists() and Path(chemin).stat().st_size > 0
