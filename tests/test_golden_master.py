"""Test de non-régression hydraulique (photo de référence / golden master).

Deux contrôles contre la photo gelée dans tests/golden_master/ :
1. les résultats enregistrés du projet de référence (aucun calcul relancé) ;
2. la preuve complète : la simulation est rejouée par EPANET sur une copie du projet, comme pour un projet neuf.
   Sans elle, une modification du calcul passait inaperçue, puisque le premier contrôle relit un fichier.
"""

import sys
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent
PROJECT = "SC2026-Base"

sys.path.insert(0, str(TESTS_DIR))
import compare_golden_master as gm  # noqa: E402


def test_golden_master_results_unchanged():
    """Les résultats actuels doivent être identiques à la photo de référence."""
    if not gm.reference_path(PROJECT).exists():
        pytest.skip(f"Aucune photo de référence pour {PROJECT}")
    if not (REPO_ROOT / "projects" / PROJECT / "results_core.json").exists():
        pytest.skip(f"Résultats absents pour {PROJECT}")
    assert gm.mode_compare(PROJECT) == 0, "Régression hydraulique détectée : les résultats ont changé."


def test_evolution_decidee_ne_vaut_que_pour_les_calculs_anterieurs():
    """Un calcul fait après la décision doit donner les nouvelles valeurs ; hors décision, la photo ne bouge jamais."""
    photo = gm.load_reference(PROJECT)
    evolutions = photo["meta"]["evolutions"]
    assert [e["adr"] for e in evolutions] == ["0022", "0036"]
    assert gm.photo_a_la_date(photo, "2026-12-27T08:00:00") == photo == gm.photo_a_la_date(photo, None)
    recente = gm.photo_a_la_date(photo, "2026-12-26T08:00:00")
    ecarts = gm.compare(photo, recente["metrics"], gm.load_tolerances()).failures
    assert sorted(c for c, *_ in ecarts) == ["metrics.variants.count", "metrics.variants.selected"]
    points = evolutions[0]["points"]
    ancienne = gm.photo_a_la_date(photo, "2026-10-25T14:53:25")
    ecarts = gm.compare(photo, ancienne["metrics"], gm.load_tolerances()).failures
    valeurs = {c: n for c, _, n, _ in ecarts}
    assert {p["chemin"]: p["avant"] for p in points}.items() <= valeurs.items()
    assert set(valeurs) - {p["chemin"] for p in points} == {"metrics.variants.count"}     # ADR 0036, plus récent
    assert len(points) == 4 and not any("nodes_" in p["chemin"] or "summary" in p["chemin"] for p in points)


def test_golden_master_simulation_rejouee():
    """Le code actuel doit recalculer les valeurs de la photo, pas seulement les relire."""
    if not gm.reference_path(PROJECT).exists():
        pytest.skip(f"Aucune photo de référence pour {PROJECT}")
    assert gm.mode_resimulate(PROJECT, keep=False) == 0, "Régression hydraulique : la simulation rejouée diffère de la photo."
