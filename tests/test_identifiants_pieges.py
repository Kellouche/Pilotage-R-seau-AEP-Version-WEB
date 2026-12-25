"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Un identifiant du modèle importé s'affiche toujours comme du texte.
        EPANET accepte presque tous les caractères dans un nom de nœud : un fichier
        .inp reçu d'un tiers peut porter une balise qui exécuterait du code dans le
        navigateur de celui qui ouvre les résultats.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
PIEGE = "<img/src='x'onerror=X(1)>"

# Valeurs issues du modèle ou des agents (qui citent ses éléments), insérées par le script hérité.
VALEURS = [
    "source", "leaf", "bottleneckPipe", "bottleneckReason", "action", "pipeId", "agentName", "status",
    "constat", "proposition", "impact", "priorite", "text", "p", "fig.name", "fig.path", "report.name",
    "error.message", "item.scenario", "scenarioName", "profileName", "currentFigure.name", "workflow.worst_scenario",
]
CHAMPS = ["action.action", "action.evidence", "action.expected_impact", "action.trigger_threshold", "summary.worst_node"]


def _scripts_simulation():
    fichiers = sorted((RACINE / "static/js").glob("hp-simulation-*.js"))
    assert len(fichiers) == 7
    return "".join(f.read_text(encoding="utf-8") for f in fichiers)


def _insertions():
    texte = _scripts_simulation()
    for ligne in texte.splitlines():
        # Un libellé d'option ou une adresse n'est pas interprété comme du HTML.
        if "<" in ligne:
            yield from ((m.strip(), ligne.strip()) for m in re.findall(r"\$\{([^{}]*)\}", ligne))


def test_script_herite_echappe_les_valeurs_du_modele():
    brutes = [
        ligne for expression, ligne in _insertions()
        if expression in VALEURS or any(expression.startswith(c) for c in CHAMPS)
    ]
    # « ${impact ? … } » contient des accolades imbriquées : seule l'expression intérieure est relevée.
    assert brutes == []


def test_aucune_valeur_du_modele_dans_un_attribut_de_clic():
    texte = _scripts_simulation()
    assert not re.search(r'onclick="[^"]*\$\{', texte)


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
def test_legende_des_plans_en_texte():
    script = """
global.window = {}; global.document = { documentElement: {} }; global.getComputedStyle = () => ({ getPropertyValue: () => '' });
const fs = require('fs'), vm = require('vm');
vm.runInThisContext(fs.readFileSync('static/js/hp-plans.js', 'utf8'));
const liste = {}, piege = process.argv[1];
window.HPPlans.legende({ querySelector: () => liste }, [{ id: piege, libelle: 'Vers ' + piege, couleur: 'red' }, { libelle: piege, note: true }]);
console.log(JSON.stringify(liste.innerHTML));
"""
    r = subprocess.run(["node", "-e", script, PIEGE], cwd=RACINE, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    html = json.loads(r.stdout)
    assert "<img" not in html
    assert html.count("&#60;img") == 3
