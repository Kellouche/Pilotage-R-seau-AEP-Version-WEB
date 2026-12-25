"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Les réglages d'un calcul viennent du navigateur : ils ne choisissent jamais un fichier à lire ni un dossier où
        écrire, sinon un calcul atteindrait le projet d'une autre organisation.
"""

from pathlib import Path

import pytest

from core.csv_curve_exporter import export_pressure_time_series
from core.epanet_patterns import DEFAULT_SCENARIOS, ScenarioInconnu, lire_scenario
from web_core.config_simulation import construire_config
from web_core.web_simulation_pipeline import _build_args, run_web_simulation

PIEGES = ["x/../../../autre/depose", "..\\..\\autre", "NORMAL/../x", "inconnu", "C:/x"]


@pytest.mark.parametrize("nom", PIEGES)
def test_scenario_hors_catalogue_refuse(nom):
    with pytest.raises(ScenarioInconnu):
        construire_config({"scenario": nom})
    with pytest.raises(ScenarioInconnu):   # demande enregistrée avant la correction, ou venue d'une autre route
        run_web_simulation("projet", "absent.inp", scenario=nom)


def test_scenarios_du_catalogue_acceptes_tels_quels():
    for nom in [*DEFAULT_SCENARIOS, "normal", "Pointe"]:
        assert lire_scenario(nom) == nom
    assert lire_scenario(None) == lire_scenario("") == "NORMAL"
    assert construire_config({})["scenario"] == "normal"


def test_aucun_chemin_ne_vient_des_reglages():
    voulu = vars(_build_args("moi", "projects/moi/data/m.inp", "normal", {}))
    textes = [c for c, v in voulu.items() if c != "profile" and (v is None or isinstance(v, str)) and c not in ("mode_pompe", "comparatif_scope")]
    assert {"inp", "project", "courbes_dir", "log_technique", "rapport_decision", "config_json"} <= set(textes)
    recu = vars(_build_args("moi", "projects/moi/data/m.inp", "normal", {c: "projects/autre/x" for c in textes}))
    assert {c: recu[c] for c in textes} == {c: voulu[c] for c in textes}


def test_reglages_legitimes_toujours_pris():
    recu = _build_args("moi", "m.inp", "normal", {"pressureMin": 25, "mode_pompe": "speed", "max_rounds": 3, "profile": "POINTE", "skip_courbes": True})
    assert (recu.seuil, recu.mode_pompe, recu.max_rounds, recu.profile, recu.skip_courbes) == (25.0, "speed", 3, "POINTE", True)


def test_csv_reste_dans_le_projet(tmp_path):
    (tmp_path / "moi").mkdir()
    ecrit = Path(export_pressure_time_series(str(tmp_path / "moi"), {"N1": [1.0]}, [0.0], scenario=PIEGES[0]))
    assert ecrit.resolve().parent == (tmp_path / "moi" / "data_csv").resolve()
