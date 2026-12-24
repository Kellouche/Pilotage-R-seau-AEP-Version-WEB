"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-31
Date de modification : 2026-12-24
Objet : Chemins critiques : tous suivent le trajet réel de l'eau (ADR 0021), sur un petit réseau calculé par EPANET.
        PRES est tout près de la bâche BASSE par une conduite fermée ; son eau vient du réservoir HAUT, par le détour.
"""
import pytest

from core.epanet_interface import charger_reseau, lancer_simulation
from core.hydraulic_path_analysis import analyze_critical_hydraulic_paths, format_critical_paths_summary
from core.profils_critiques import SOURCES_MAX, _simulate_profiles_for_sources, ecrire_profils_ensemble

RESEAU = """[JUNCTIONS]
 A     10  0
 B     10  0
 PRES  10  5
 BOUT  12  3

[RESERVOIRS]
 HAUT   60
 BASSE  40

[PIPES]
 C1  HAUT   A     1000  200  130  0  Open
 C2  A      B     1000  200  130  0  Open
 C3  B      PRES  1000  150  130  0  Open
 C4  BASSE  PRES  50    200  130  0  Closed
 C5  A      BOUT  800   80   130  0  Open

[TIMES]
 Duration            2:00
 Hydraulic Timestep  1:00

[OPTIONS]
 Units     LPS
 Headloss  H-W

[COORDINATES]
 HAUT  0    0
 A     10   0
 B     20   0
 PRES  30   0
 BASSE 31   0
 BOUT  10   10

[END]
"""


@pytest.fixture
def inp(tmp_path):
    chemin = tmp_path / "detour.inp"
    chemin.write_text(RESEAU, encoding="utf-8")
    return chemin


@pytest.fixture
def series(inp):
    wn = charger_reseau(str(inp))
    try:
        r = lancer_simulation(wn)
    finally:
        wn.unload()
    return {"pressure_results": r["node"]["pressure_ts"], "velocity_results": r["link"]["velocity_ts"], "time_hours": r["time"]["hours"]}


def test_le_rapport_suit_l_eau_et_non_le_plus_court_chemin(inp, series):
    chemins = analyze_critical_hydraulic_paths(str(inp), critical_nodes=["PRES"], sources=["HAUT", "BASSE"], **series)
    chemin = chemins["PRES"]
    assert chemin["source"] == "HAUT"
    assert [s["pipe_id"] for s in chemin["segments"]] == ["C1", "C2", "C3"]
    assert chemin["path_length_m"] == pytest.approx(3000)
    # Bilan exact : cote du réservoir − pertes − altitude = pression EPANET à l'arrivée
    assert 60 - chemin["total_head_loss_m"] - 10 == pytest.approx(min(series["pressure_results"]["PRES"]), abs=0.01)
    assert "HAUT → PRES" in "\n".join(format_critical_paths_summary(chemins))


def test_sans_series_le_calcul_est_relance(inp):
    chemins = analyze_critical_hydraulic_paths(str(inp), {}, ["PRES"], ["HAUT", "BASSE"], [])
    assert chemins["PRES"]["source"] == "HAUT"


def test_une_source_ou_un_noeud_inconnu_n_a_pas_de_chemin(inp, series):
    assert analyze_critical_hydraulic_paths(str(inp), critical_nodes=["HAUT", "ABSENT"], sources=["HAUT", "BASSE"], **series) == {}


def test_les_profils_partent_de_la_source_qui_alimente(inp):
    branches = _simulate_profiles_for_sources(inp)
    assert set(branches) == {"PRES", "BOUT"}
    assert {b["source"] for b in branches.values()} == {"HAUT"}
    assert [r["segment"] for r in branches["PRES"]["rows"]] == ["C1", "C2", "C3"]
    chutes = [r["chute_pression_m"] for r in branches["PRES"]["rows"]]
    assert chutes[0] == 0 and chutes == sorted(chutes) and chutes[-1] == branches["PRES"]["max_drop"]


def test_cinq_sources_au_plus_les_plus_penalisees(tmp_path):
    n = SOURCES_MAX + 2
    lignes = ["[JUNCTIONS]"] + [f" M{i} 10 0\n F{i} 10 {i + 1}" for i in range(n)] + ["[RESERVOIRS]"] + [f" R{i} 60" for i in range(n)]
    lignes += ["[PIPES]"] + [f" P{i} R{i} M{i} 500 150 130 0 Open\n Q{i} M{i} F{i} 500 150 130 0 Open" for i in range(n)]
    chemin = tmp_path / "sources.inp"
    chemin.write_text("\n".join(lignes + ["[OPTIONS]", " Units LPS", " Headloss H-W", "[END]", ""]), encoding="utf-8")
    assert {b["source"] for b in _simulate_profiles_for_sources(chemin).values()} == {f"R{i}" for i in range(2, n)}


def test_la_carte_ecarte_une_source_qui_n_alimente_pas_la_cible(inp, tmp_path):
    from core.pressure_map_overlay import export_pressure_drop_map
    sortie = tmp_path / "carte.png"
    export_pressure_drop_map(str(inp), "HAUT", ["PRES", "BOUT"], str(sortie))
    assert sortie.stat().st_size > 0
    with pytest.raises(ValueError, match="BASSE"):
        export_pressure_drop_map(str(inp), "BASSE", ["PRES"], str(tmp_path / "vide.png"))


def test_les_profils_d_un_calcul_precedent_ne_sont_jamais_relus(inp, tmp_path):
    branches, bilan = ecrire_profils_ensemble(tmp_path, inp)
    assert set(branches) == {"PRES", "BOUT"} and bilan["pas_total"] == 3
    chemin = tmp_path / "outputs/courbes/pression_vitesse/profils_chute_pression_ensemble.csv"
    assert "HAUT,PRES" in chemin.read_text(encoding="utf-8")
    chemin.write_text("profils d'un autre calcul", encoding="utf-8")
    with pytest.raises(Exception):  # noqa: B017 — quel que soit l'échec, l'ancien fichier doit avoir disparu
        ecrire_profils_ensemble(tmp_path, tmp_path / "absent.inp")
    assert not chemin.exists()
