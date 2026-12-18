"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Tests de la ligne piézométrique de publication : charge le long du chemin, annotations
        (pression, pertes de charge, déficit dû au relief), choix du chemin le plus défavorable,
        écriture de la figure.
"""

from pathlib import Path

from core.figures_piezometrie import choisir_chemin, figure_piezometrie, points_du_chemin

COTES = {"R1": 185.0, "J1": 172.0, "J2": 168.0}
CHEMIN = {
    "source": "R1", "target": "J2",
    "segments": [
        {"node_to": "J1", "length_m": 500.0, "head_loss_m": 5.0, "pipe_id": "P1"},
        {"node_to": "J2", "length_m": 400.0, "head_loss_m": 6.0, "pipe_id": "P2"},
    ],
}


def test_points_et_annotations():
    profil = points_du_chemin(CHEMIN, COTES, 185.0, 25.0)
    assert profil["longueur"] == 900.0
    assert profil["pire"]["pression"] == 6.0      # 174 - 168
    assert profil["pire"]["pertes"] == 11.0       # 185 - 174
    assert profil["pire"]["deficit"] == 8.0       # (168 + 25) - 185
    assert profil["pire"]["pression"] + profil["pire"]["pertes"] + profil["pire"]["deficit"] == 25.0
    # La pression annotée se lit sur le point réellement tracé (même nœud, même terrain, même charge).
    point = profil["points"][profil["pire_index"]]
    assert point is profil["pire"]
    assert point["noeud"] == profil["pire"]["noeud"]
    assert profil["pire"]["pression"] == point["charge"] - point["terrain"]


def test_choisir_chemin_le_plus_defavorable():
    chemins = {
        "A": CHEMIN,
        "B": dict(CHEMIN, target="J1", segments=[CHEMIN["segments"][0]]),
    }
    assert choisir_chemin(chemins, COTES, 25.0)["target"] == "J2"


def test_figure_ecrite(tmp_path):
    sortie = figure_piezometrie(CHEMIN, COTES, {"R1"}, set(),
                                {"pression_min": 25.0, "pression_max": 60.0}, tmp_path / "p.png")
    assert Path(sortie).exists() and Path(sortie).stat().st_size > 0
