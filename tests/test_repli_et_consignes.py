"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Repli « indicatif » quand les règles de décision sont inutilisables, consignes de maintenance
        citant toujours les nœuds les plus défavorables, et classement des sorties de l'organisation.
"""

import json
from pathlib import Path

import pytest

from core.critical_crossing import generate_operating_instructions
from core.decision_readiness import DEFAULT_RULES_PATH, REGLES_DE_REPLI, evaluate_data_readiness


@pytest.mark.parametrize("contenu", [
    None, "", "{", "[]", "{}", '{"decision_status_rule": null}',
    '{"decision_status_rule": {"required_inputs": []}}',
])
def test_regles_inutilisables_restent_indicatives(tmp_path, contenu):
    regles = tmp_path / "regles.json"
    if contenu is not None:
        regles.write_text(contenu, encoding="utf-8")
    bilan = evaluate_data_readiness(tmp_path, rules_path=regles)
    assert bilan["status"] == "indicatif_uniquement"
    assert "pressure_timeseries_min_3_points" in bilan["missing_inputs"]


def test_repli_identique_aux_regles_livrees():
    livrees = json.loads((Path(__file__).parents[1] / DEFAULT_RULES_PATH).read_text(encoding="utf-8"))
    assert REGLES_DE_REPLI["decision_status_rule"] == livrees["decision_status_rule"]


def _heure(heure, sous, sur=()):
    return {"hour": heure, "total_score": 6, "under_pressure_nodes": list(sous),
            "over_pressure_nodes": list(sur), "low_velocity_nodes": [], "high_velocity_nodes": []}


def test_maintenance_cite_les_noeuds_les_plus_defavorables():
    heures = [
        _heure(8, [("N5", 15.0), ("N1", 3.0), ("N3", 9.0)], [("H1", 75.0), ("H2", 90.0)]),
        _heure(9, [("N1", 2.0), ("N4", 9.0), ("N2", 18.0)], [("H2", 88.0), ("H3", 80.0)]),
    ]
    consigne = generate_operating_instructions({}, heures)["instructions"][0]
    # N1 revient aux deux heures : cité une seule fois ; N3 et N4 à égalité, départagés par leur nom.
    assert consigne["priority_nodes"] == {"under_pressure": ["N1", "N3", "N4"],
                                          "over_pressure": ["H2", "H3", "H1"]}
    assert "sur secteur N1, N3 ;" in consigne["maintenance_instruction"]
    assert "PRV sur H2, H3" in consigne["maintenance_instruction"]
    assert "N1 (2.0m)" in consigne["pressure_instruction"]


def test_sorties_de_l_organisation_classees(connecter, monkeypatch):
    from hydropilot import create_app
    from web_core import web_routes_outputs

    class Magasin:
        def list_project_artifacts(self, **_):
            return ["outputs/cartes/pressions.png", "outputs/graphiques_300_dpi/a.png",
                    "outputs/rapports/note.txt", "outputs/reseaux_futurs/futur.inp"]

    app = create_app("testing")
    client = connecter(app)
    monkeypatch.setattr(web_routes_outputs, "get_project_manager_saas", Magasin)
    donnees = client.get("/get_outputs_list/SC2026-Base").get_json()
    assert [f["url"] for f in donnees["cartes"]] == ["/outputs/SC2026-Base/cartes/pressions.png"]
    assert [f["path"] for f in donnees["courbes"]] == ["graphiques_300_dpi/a.png"]
    assert [f["type"] for f in donnees["rapports"]] == ["document"]
