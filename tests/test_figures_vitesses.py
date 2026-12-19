"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Tests des figures de vitesses et du bilan des conduites : classes de pointe, exclusion
        des pompes et vannes, durées sous le seuil d'autocurage et au-dessus du seuil haut,
        heure de pointe lue dans le .inp, écriture des figures (enveloppe, carte, linéaire).
"""

from pathlib import Path

from core.figures_vitesses import (
    bilan_vitesses,
    classe_vitesse,
    classes_vitesse,
    figure_carte_vitesses,
    figure_enveloppe_vitesses,
    figure_lineaire_vitesses,
    pointe_demande,
)

SEUILS = {"vitesse_min": 0.5, "vitesse_max": 1.5}
GEOMETRIE = {
    "link_types": {"P1": "pipe", "P2": "pipe", "P3": "pipe", "V1": "valve", "POMPE": "pump"},
    "link_diameters": {"P1": 200.0, "P2": 100.0, "P3": 150.0},
    "link_lengths": {"P1": 1000.0, "P2": 500.0, "P3": 250.0},
}


def test_classes_et_classement():
    classes = classes_vitesse(SEUILS)
    assert [c["cle"] for c in classes] == ["nul", "tres_bas", "bas", "autocurage", "ok", "haut"]
    assert classe_vitesse(0.0, classes)["cle"] == "nul"
    assert classe_vitesse(0.05, classes)["cle"] == "tres_bas"
    assert classe_vitesse(0.2, classes)["cle"] == "bas"
    assert classe_vitesse(0.4, classes)["cle"] == "autocurage"
    assert classe_vitesse(1.0, classes)["cle"] == "ok"
    assert classe_vitesse(2.0, classes)["cle"] == "haut"


def test_classes_sans_classe_vide_quand_le_seuil_tombe_sur_une_borne():
    # Seuil d'autocurage 0,3 m/s (AKID) : plus de classe « 0,3 à 0,3 m/s ».
    classes = classes_vitesse({"vitesse_min": 0.3, "vitesse_max": 2.0})
    assert [c["libelle"] for c in classes] == [
        "Débit nul", "Moins de 0,1 m/s", "0,1 à 0,3 m/s", "0,3 à 2 m/s", "Plus de 2 m/s"]
    assert classe_vitesse(0.25, classes)["cle"] == "bas"
    assert classe_vitesse(0.3, classes)["cle"] == "bas"
    assert classe_vitesse(0.31, classes)["cle"] == "ok"
    # Seuil sous 0,1 : une seule classe de stagnation.
    libelles = [c["libelle"] for c in classes_vitesse({"vitesse_min": 0.05, "vitesse_max": 1.0})]
    assert libelles == ["Débit nul", "Moins de 0,05 m/s", "0,05 à 1 m/s", "Plus de 1 m/s"]


def test_bilan_vitesses_conduites_seules_et_durees():
    sim = {
        "time_hours": [0.0, 1.0, 2.0],
        "link_velocity_ts": {
            "P1": [0.0, 0.0, 0.0],
            "P2": [-0.4, -0.6, -0.2],
            "P3": [1.0, 1.6, 1.2],
            "V1": [2.0, 2.0, 2.0],
            "POMPE": [3.0, 3.0, 3.0],
        },
    }
    bilan = bilan_vitesses(sim, SEUILS, GEOMETRIE)
    assert {ligne["id"] for ligne in bilan["lignes"]} == {"P1", "P2", "P3"}
    p2 = next(ligne for ligne in bilan["lignes"] if ligne["id"] == "P2")
    assert p2["pointe"] == 0.6 and p2["sous"] == 1.0 and p2["dessus"] == 0.0
    assert p2["longueur"] == 500.0 and p2["diametre"] == 100.0
    p3 = next(ligne for ligne in bilan["lignes"] if ligne["id"] == "P3")
    assert p3["dessus"] == 1.0
    assert sum(r["n"] for r in bilan["repartition"]) == 3
    assert bilan["total_km"] == 1.75


def test_pointe_demande(tmp_path):
    inp = tmp_path / "x.inp"
    inp.write_text(
        "[OPTIONS]\n Pattern 1\n"
        "[PATTERNS]\n 1 1.0\n 1 2.0\n"
        "[DEMANDS]\n J1 10\n J2 5\n",
        encoding="utf-8",
    )
    heure, debit = pointe_demande(inp)
    assert heure == 1.0 and debit == 30.0


def test_figures_ecrites(tmp_path):
    sim = {
        "time_hours": [0.0, 1.0, 2.0, 3.0],
        "link_velocity_ts": {
            "P1": [0.0, 0.0, 0.0, 0.0],
            "P2": [0.2, 0.3, 0.4, 0.2],
            "P3": [1.0, 1.4, 1.9, 1.1],
        },
    }
    bilan = bilan_vitesses(sim, SEUILS, GEOMETRIE)
    geometrie = {
        "node_coords": {"J1": (0.0, 0.0), "J2": (100.0, 0.0), "J3": (200.0, 50.0), "R1": (-50.0, 0.0)},
        "node_types": {"J1": "junction", "J2": "junction", "J3": "junction", "R1": "reservoir"},
        "segments": [
            {"id": "P1", "from": "R1", "to": "J1", "length_m": 1000.0},
            {"id": "P2", "from": "J1", "to": "J2", "length_m": 500.0},
            {"id": "P3", "from": "J2", "to": "J3", "length_m": 250.0},
        ],
    }
    sorties = (
        figure_enveloppe_vitesses(bilan, SEUILS, tmp_path / "enveloppe.png", pointe=(2.0, 30.0)),
        figure_carte_vitesses(bilan, geometrie, SEUILS, tmp_path / "carte.png"),
        figure_lineaire_vitesses(bilan, tmp_path / "lineaire.png"),
    )
    for chemin in sorties:
        assert Path(chemin).exists() and Path(chemin).stat().st_size > 0
