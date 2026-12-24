"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Tronçons critiques : l'analyse porte sur le modèle réellement calculé (scénario, durée), jamais sur un autre
        fichier du projet, et lit les séries à l'instant exact.
"""
import pytest

from core.critical_crossing import _instant_le_plus_proche, run_critical_crossing_analysis

RESEAU = """[JUNCTIONS]
 A  10  {debit}
 B  10  {debit}

[RESERVOIRS]
 R  60

[PIPES]
 P1  R  A  1000  150  130  0  Open
 P2  A  B  1000  150  130  0  Open

[TIMES]
 Duration            {duree}:00
 Hydraulic Timestep  1:00

[OPTIONS]
 Units     LPS
 Headloss  H-W

[END]
"""


@pytest.fixture
def projet(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "a_projet.inp").write_text(RESEAU.format(debit=1, duree=0), encoding="utf-8")
    calcule = tmp_path / "calcule.inp"
    calcule.write_text(RESEAU.format(debit=25, duree=6), encoding="utf-8")
    return tmp_path, calcule


def _heures(resultat):
    return sorted(h["hour"] for h in resultat["critical_hours"])


def test_le_modele_calcule_est_analyse_et_non_le_premier_fichier(projet):
    dossier, calcule = projet
    resultat = run_critical_crossing_analysis(str(dossier), velocity_min=0.0, inp_path=str(calcule))
    assert _heures(resultat) == [0, 1, 2, 3, 4, 5, 6]
    # Sans modèle transmis, celui du projet : un seul instant, aucun problème de pression.
    assert _heures(run_critical_crossing_analysis(str(dossier), velocity_min=0.0)) == []


def test_un_csv_laisse_par_un_autre_calcul_est_ignore(projet):
    dossier, calcule = projet
    courbes = dossier / "outputs" / "courbes" / "pression_vitesse"
    courbes.mkdir(parents=True)
    (courbes / "pressure_time_series.csv").write_text("Time_h,A\n99,1\n", encoding="utf-8")
    assert 99 not in _heures(run_critical_crossing_analysis(str(dossier), velocity_min=0.0, inp_path=str(calcule)))


def test_instant_exact_quand_le_pas_est_court():
    quarts = [k / 4 for k in range(9)]
    assert _instant_le_plus_proche(quarts, 1.5) == 6
    assert _instant_le_plus_proche([0, 1, 2], 1.75) == 2
    assert _instant_le_plus_proche([0, 1, 2], 5) is None and _instant_le_plus_proche([], 0) is None


def test_bache_et_reservoir_nommes_comme_dans_l_interface():
    """EPANET « reservoir » : niveau fixe, donc bâche ; « tank » : niveau variable, donc réservoir."""
    from core.agent_conference import _inventory_brief
    from core.network_inventory import list_elements_lines
    composants = {"nodes": {"all": ["J", "R-1", "T-1"], "junctions": ["J"], "reservoirs": ["R-1"], "tanks": ["T-1", "T-2"]},
                  "links": {"all": [], "pipes": [], "pumps": [], "valves": []}}
    lignes = list_elements_lines(composants)
    assert any(x.split(":")[0].strip() == "- Bâches" and "R-1" in x for x in lignes)
    assert any(x.split(":")[0].strip() == "- Réservoirs" and "T-1" in x for x in lignes)
    assert "baches=1, reservoirs=2" in _inventory_brief(composants, {})
