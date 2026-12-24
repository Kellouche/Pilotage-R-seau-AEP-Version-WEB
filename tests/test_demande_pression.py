"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-19
Date de modification : 2026-12-24
Objet : Tests de la demande dépendante de la pression (PDA, ADR 0009) pour les scénarios
        source seule : débit livré, déficit, mode DDA/PDA et raison sans seuil de projet.
"""

from __future__ import annotations

import json
from pathlib import Path

from core.profils_critiques import _simulate_profiles_for_sources, _write_inp_with_closed_links
from scripts.visualize_branches_critiques import create_map

PDA_PARAMS = {"pmin": 0.0, "preq": 20.0, "pexp": 0.5}

# Deux réservoirs, six jonctions de demande : R1 alimente correctement le réseau,
# R2 ne dispose que d'une conduite DN 40 de 2 000 m (source volontairement faible).
RESEAU_INP = """
[TITLE]
Reseau de test PDA

[JUNCTIONS]
 J1  0  10
 J2  0  10
 J3  0  10
 J4  0  10
 J5  0  10
 J6  0  10

[RESERVOIRS]
 R1  100
 R2  100

[PIPES]
 P1  R1  J1  500   300  100  0  Open
 P2  R2  J1  2000  40   100  0  Open
 P12 J1  J2  300   200  100  0  Open
 P23 J2  J3  300   200  100  0  Open
 P34 J3  J4  300   200  100  0  Open
 P45 J4  J5  300   200  100  0  Open
 P56 J5  J6  300   200  100  0  Open

[DEMANDS]
 J1  10
 J2  10
 J3  10
 J4  10
 J5  10
 J6  10

[COORDINATES]
 R1  0    100
 R2  0    300
 J1  100  200
 J2  200  200
 J3  300  200
 J4  400  200
 J5  500  200
 J6  600  200

[OPTIONS]
 Units  LPS
 Headloss  H-W

[END]
"""


def _ecrire_reseau(tmp_path: Path) -> Path:
    data = tmp_path / "projet" / "data"
    data.mkdir(parents=True)
    inp = data / "reseau.inp"
    inp.write_text(RESEAU_INP, encoding="utf-8")
    return inp


def _reseau_source_faible(tmp_path: Path, inp: Path) -> Path:
    """Copie du réseau où la conduite P1 de R1 est fermée : R2 seule alimente."""
    sortie = tmp_path / "reseau_source_faible.inp"
    _write_inp_with_closed_links(inp, sortie, {"P1"})
    return sortie


def test_pda_debit_livre_inferieur_ou_egal_demande(tmp_path):
    inp = _ecrire_reseau(tmp_path)
    faible = _reseau_source_faible(tmp_path, inp)

    bilan: dict = {}
    _simulate_profiles_for_sources(
        faible, ["R2"], bilan=bilan, demande_pression=PDA_PARAMS
    )

    demande = bilan["demande"]
    assert demande["mode"] == "PDA"
    assert bilan["unite_debit"] == "LPS"
    assert demande["debit_livre"] <= demande["debit_demande"]
    assert abs(demande["debit_demande"] - demande["debit_livre"] - demande["deficit"]) < 0.01
    assert demande["deficit"] > 0
    assert demande["deficit_pct"] > 0


def test_source_faible_deficit_pda_et_avertissement_dda(tmp_path):
    inp = _ecrire_reseau(tmp_path)
    faible = _reseau_source_faible(tmp_path, inp)

    bilan_pda: dict = {}
    _simulate_profiles_for_sources(
        faible, ["R2"], bilan=bilan_pda, demande_pression=PDA_PARAMS
    )
    assert bilan_pda["demande"]["deficit_pct"] > 0
    assert bilan_pda["demande"]["pmin"] == 0.0
    assert bilan_pda["demande"]["preq"] == 20.0
    assert bilan_pda["demande"]["pexp"] == 0.5

    bilan_dda: dict = {}
    _simulate_profiles_for_sources(faible, ["R2"], bilan=bilan_dda)
    assert any(
        "negative pressures" in message.lower()
        for message in bilan_dda["avertissements"]
    )


def test_sans_demande_pression_reste_dda(tmp_path):
    inp = _ecrire_reseau(tmp_path)
    faible = _reseau_source_faible(tmp_path, inp)

    bilan: dict = {}
    _simulate_profiles_for_sources(faible, ["R2"], bilan=bilan)

    demande = bilan["demande"]
    assert demande["mode"] == "DDA"
    assert demande["pmin"] is None
    assert demande["preq"] is None
    assert demande["pexp"] is None
    assert demande["debit_livre"] == demande["debit_demande"]
    assert demande["deficit"] == 0


def test_create_map_sans_seuil_indique_dda(tmp_path):
    inp = _ecrire_reseau(tmp_path)
    project_path = inp.parent.parent
    output_dir = tmp_path / "cartes"

    assert create_map(project_path, output_dir, seuil_service=None)

    bilan_path = (
        project_path / "outputs" / "courbes" / "pression_vitesse" / "profils_bilan_epanet.json"
    )
    bilan = json.loads(bilan_path.read_text(encoding="utf-8"))

    source_only = {k: v for k, v in bilan.items() if k.startswith("source_only:")}
    assert source_only
    for entree in source_only.values():
        assert entree["demande"]["mode"] == "DDA"
        assert entree["demande"]["raison"] == "seuil de pression du projet non défini"
    assert bilan["ensemble"]["demande"]["mode"] == "DDA"


def test_sources_seules_a_la_demande(tmp_path):
    """Sans l'option (ADR 0017), seul le réseau complet est analysé et les anciennes cartes par source sont retirées."""
    project_path = tmp_path / "projet"
    (project_path / "data").mkdir(parents=True)
    (project_path / "data" / "reseau.inp").write_text(RESEAU_INP, encoding="utf-8")
    cartes = project_path / "outputs" / "cartes"
    courbes = project_path / "outputs" / "courbes" / "pression_vitesse"

    assert create_map(project_path, cartes, seuil_service=20.0)
    assert (cartes / "branches_critiques_projet_source_R1.png").exists()
    ensemble = (courbes / "profils_chute_pression_ensemble.csv").read_text(encoding="utf-8")
    (cartes / "carte_profils_chute_pression_R1.png").write_bytes(b"ancienne")

    assert create_map(project_path, cartes, seuil_service=20.0, sources_seules=False)
    assert not list(cartes.glob("*source_*")) and not list(cartes.glob("carte_profils_*"))
    assert not list(courbes.glob("*source_*"))
    bilan = json.loads((courbes / "profils_bilan_epanet.json").read_text(encoding="utf-8"))
    assert list(bilan) == ["ensemble"]
    # L'analyse du réseau complet ne change pas.
    assert (courbes / "profils_chute_pression_ensemble.csv").read_text(encoding="utf-8") == ensemble
