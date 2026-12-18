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


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
def test_piezometrie_points_coherents():
    script = (
        "global.window = {};"
        f"require({json.dumps(str(RACINE / 'static' / 'js' / 'hp-analyse-piezometrie.js'))});"
        "const P = window.HPAnalysePiezo;"
        "const chemin = { source: 'R1', target: 'J2', segments: ["
        "  { node_to: 'J1', length_m: 500, head_loss_m: 5 },"
        "  { node_to: 'J2', length_m: 400, head_loss_m: 6 } ] };"
        "const d = P.points(chemin, { R1: 185, J1: 172, J2: 168 }, 185, 25);"
        "const p = d.pire;"
        "if (Math.abs(p.pression - (p.charge - p.terrain)) > 1e-9) { process.exit(1); }"
        "const i = d.points.findIndex(q => q.noeud === p.noeud && q.x === p.x);"
        "if (i < 0 || d.points[i].terrain !== p.terrain || d.points[i].charge !== p.charge) { process.exit(2); }"
        "if (Math.abs(p.pression - 6) > 1e-9) { process.exit(3); }"
        "const choisi = P.choisirChemin({ A: { source: 'R1', target: 'J1', segments: [{ node_to: 'J1', length_m: 500, head_loss_m: 5 }] },"
        "  B: { source: 'R1', target: 'J2', segments: [{ node_to: 'J1', length_m: 500, head_loss_m: 5 }, { node_to: 'J2', length_m: 400, head_loss_m: 6 }] } },"
        "  { R1: 185, J1: 172, J2: 168 }, { R1: 185 }, 25);"
        "if (choisi !== 'B') { process.exit(4); }"
    )
    subprocess.run(["node", "-e", script], check=True, cwd=RACINE, timeout=30)
