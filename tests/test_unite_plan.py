"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Règle d'unité du plan partagée entre Python (core.plot_layout.unite_plan) et
        JavaScript (HPPlanOutils.unite) : rapport médian longueur de conduite / distance
        sur le plan ≈ 1 → « m ». Le test de parité est ignoré si node est absent.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from core.plot_layout import unite_plan

RACINE = Path(__file__).resolve().parent.parent

COORDONNEES = {"N1": {"x": 0.0, "y": 0.0}, "N2": {"x": 100.0, "y": 0.0}, "N3": {"x": 100.0, "y": 100.0}}
LIENS = [
    {"id": "L1", "from": "N1", "to": "N2"},
    {"id": "L2", "from": "N2", "to": "N3"},
]
SEGMENTS_METRIQUES = [
    {"pipe_id": "L1", "length_m": 100.0},
    {"pipe_id": "L2", "length_m": 100.0},
]
SEGMENTS_SANS_UNITE = [
    {"pipe_id": "L1", "length_m": 10000.0},
    {"pipe_id": "L2", "length_m": 10000.0},
]


def test_unite_metrique():
    assert unite_plan(COORDONNEES, LIENS, SEGMENTS_METRIQUES) == "m"


def test_unite_sans_unite():
    assert unite_plan(COORDONNEES, LIENS, SEGMENTS_SANS_UNITE) == ""


def test_unite_sans_segment():
    assert unite_plan(COORDONNEES, LIENS, []) == ""


def _executer_js(donnees, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node absent : parité Python/JS non vérifiée")
    script = tmp_path / "parite.js"
    script.write_text(
        "const fs = require('fs');\n"
        "global.window = {};\n"
        "eval(fs.readFileSync(process.argv[2], 'utf8'));\n"
        "const d = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));\n"
        "process.stdout.write(window.HPPlanOutils.unite(d.coordonnees, d.liens, d.segments));\n",
        encoding="utf-8",
    )
    fichier = tmp_path / "donnees.json"
    fichier.write_text(json.dumps(donnees), encoding="utf-8")
    resultat = subprocess.run(
        [node, str(script), str(RACINE / "static" / "js" / "hp-plan-outils.js"), str(fichier)],
        capture_output=True, text=True, timeout=60,
    )
    assert resultat.returncode == 0, resultat.stderr
    return resultat.stdout


@pytest.mark.parametrize("segments", [SEGMENTS_METRIQUES, SEGMENTS_SANS_UNITE])
def test_parite_python_js(tmp_path, segments):
    donnees = {"coordonnees": COORDONNEES, "liens": LIENS, "segments": segments}
    assert _executer_js(donnees, tmp_path) == unite_plan(COORDONNEES, LIENS, segments)
