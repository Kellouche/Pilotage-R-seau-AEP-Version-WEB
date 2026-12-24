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


def test_golden_master_simulation_rejouee():
    """Le code actuel doit recalculer les valeurs de la photo, pas seulement les relire."""
    if not gm.reference_path(PROJECT).exists():
        pytest.skip(f"Aucune photo de référence pour {PROJECT}")
    assert gm.mode_resimulate(PROJECT, keep=False) == 0, "Régression hydraulique : la simulation rejouée diffère de la photo."
