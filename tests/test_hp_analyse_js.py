"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Test de la règle de durée de hp-analyse.js sur une série à un instant (régime permanent),
        exécuté par node quand il est disponible (le dépôt n'a pas de harnais JS).
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
def test_duree_hors_serie_un_instant():
    script = (
        "global.window = {};"
        f"require({json.dumps(str(RACINE / 'static' / 'js' / 'hp-analyse.js'))});"
        "const A = window.HPAnalyse;"
        "const d = A.dureeHors([5], [0], () => true);"
        "if (!Number.isNaN(d)) { process.exit(1); }"
        "const c = A.classesVitesse({ min: 0.5, max: 1.5 });"
        "if (A.classeVitesse(0, c).cle !== 'nul') { process.exit(2); }"
        "if (A.classeVitesse(1.0, c).cle !== 'ok') { process.exit(3); }"
    )
    subprocess.run(["node", "-e", script], check=True, cwd=RACINE, timeout=30)
