"""Test de non-régression hydraulique (photo de référence / golden master).

Vérifie que les résultats actuels du projet de référence restent identiques à la
photo gelée dans tests/golden_master/. Non destructif : aucune simulation n'est
relancée ici (comparaison directe des résultats existants).

La preuve complète — re-simulation intégrale sur une copie du projet puis
comparaison — s'obtient avec le script :
    python tests/compare_golden_master.py --project SC2026-Base --mode resimulate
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
