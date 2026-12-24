"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-24
Objet : Test de la règle de durée de hp-analyse.js sur une série à un instant (régime permanent),
        exécuté par node quand il est disponible (le dépôt n'a pas de harnais JS).
"""

import json
import re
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
        f"require({json.dumps(str(RACINE / 'static' / 'js' / 'hp-analyse-cartes.js'))});"
        "const A = window.HPAnalyse;"
        "const d = A.dureeHors([5], [0], () => true);"
        "if (!Number.isNaN(d)) { process.exit(1); }"
        "const c = A.classesVitesse({ min: 0.5, max: 1.5 });"
        "if (A.classeVitesse(0, c).cle !== 'nul') { process.exit(2); }"
        "if (A.classeVitesse(1.0, c).cle !== 'ok') { process.exit(3); }"
        "const c3 = A.classesVitesse({ min: 0.3, max: 2 }).map(x => x.libelle).join('|');"
        "if (c3 !== 'Débit nul|Moins de 0,1 m/s|0,1 à 0,3 m/s|0,3 à 2 m/s|Plus de 2 m/s') { process.exit(4); }"
        "if (A.classesVitesse({}).length !== 0) { process.exit(5); }"
    )
    subprocess.run(["node", "-e", script], check=True, cwd=RACINE, timeout=30)


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
def test_courbe_vitesse_sans_unite_de_pression():
    # Une courbe de vitesse ne doit jamais afficher un seuil ou une unité de pression.
    script = """
global.window = {};
function noeud(nom) {
    return {
        nom: nom, attrs: {}, enfants: [], _texte: '',
        setAttribute: function (k, v) { this.attrs[k] = String(v); },
        appendChild: function (e) { this.enfants.push(e); return e; },
        insertBefore: function (e, avant) { var i = this.enfants.indexOf(avant); this.enfants.splice(i < 0 ? 0 : i, 0, e); return e; },
        getBBox: function () { return { x: 0, y: 0, width: 10, height: 10 }; },
        get textContent() { return this._texte; },
        set textContent(v) { this._texte = v; if (v === '') { this.enfants = []; } }
    };
}
global.document = { documentElement: {}, createElementNS: function (ns, nom) { return noeud(nom); } };
global.getComputedStyle = function () { return { getPropertyValue: function () { return '#000000'; } }; };
require(%(module)s);
var A = window.HPAnalyse;
var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
A.courbe(svg, [0.4, 1.2, 1.7, 0.9], [0, 1, 2, 3], 0.5, 1.5, 'm/s', { critiqueAuDessus: true, libelleSeuilMin: "seuil d'autocurage", libelleSeuilMax: 'seuil haut' });
var textes = svg.enfants.filter(function (e) { return e.nom === 'text'; }).map(function (e) { return e._texte; });
var seuils = textes.filter(function (t) { return t && t.indexOf('seuil') === 0; });
if (seuils.length < 2) { process.exit(1); }
for (var i = 0; i < seuils.length; i++) {
    if (seuils[i].indexOf('m/s') < 0) { process.exit(2); }
    if (seuils[i].replace(/m\\/s/g, '').indexOf(' m') >= 0) { process.exit(3); }
}
var joint = seuils.join(' ');
if (joint.indexOf('20 m') >= 0 || joint.indexOf('70 m') >= 0) { process.exit(4); }
""" % {"module": json.dumps(str(RACINE / "static" / "js" / "hp-analyse.js"))}
    subprocess.run(["node", "-e", script], check=True, cwd=RACINE, timeout=30)


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
def test_barres_des_pertes():
    # Une barre par conduite, sa valeur et son diamètre ; seule la plus forte est mise en avant.
    script = """
global.window = {};
function noeud(nom) {
    return {
        nom: nom, attrs: {}, children: [], textContent: '',
        setAttribute: function (k, v) { this.attrs[k] = String(v); }, addEventListener: function () {},
        appendChild: function (e) { this.children.push(e); return e; }
    };
}
global.document = { documentElement: {}, createElementNS: function (ns, nom) { return noeud(nom); } };
global.getComputedStyle = function () { return { getPropertyValue: function (n) { return n; } }; };
require(%(module)s);
var svg = noeud('svg');
window.HPAnalyse.barres(svg, [{ id: 'P-1', perte: 27.2, detail: 'DN 152', description: '2,14 km', forte: true }, { id: 'P-2', perte: 5 }], 'm', function () {});
console.log(JSON.stringify(svg.children.map(function (g) {
    return { aria: g.attrs['aria-label'], textes: g.children.filter(function (e) { return e.nom === 'text'; }).map(function (e) { return e.textContent; }), fond: g.children.filter(function (e) { return e.nom === 'rect'; })[1].attrs.fill };
})));
""" % {"module": json.dumps(str(RACINE / "static" / "js" / "hp-analyse.js"))}
    sortie = subprocess.run(["node", "-e", script], check=True, cwd=RACINE, timeout=30, capture_output=True, text=True, encoding="utf-8").stdout
    forte, simple = json.loads(sortie)
    assert forte["aria"] == "P-1 : 27,20 m perdus, DN 152, 2,14 km. Montrer sur le plan"
    assert forte["textes"] == ["P-1", "27,2 m", "DN 152"] and simple["textes"] == ["P-2", "5,0 m"]
    assert forte["fond"] != simple["fond"]


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
def test_enveloppe_sans_seuil_aucune_ligne_de_seuil():
    # Seuil absent : aucune ligne ni valeur de repli (régime permanent comme série horaire).
    script = """
global.window = {};
function noeud(nom) {
    return {
        nom: nom, attrs: {}, enfants: [], _texte: '',
        setAttribute: function (k, v) { this.attrs[k] = String(v); },
        appendChild: function (e) { this.enfants.push(e); return e; },
        insertBefore: function (e, avant) { var i = this.enfants.indexOf(avant); this.enfants.splice(i < 0 ? 0 : i, 0, e); return e; },
        getBBox: function () { return { x: 0, y: 0, width: 10, height: 10 }; },
        get textContent() { return this._texte; },
        set textContent(v) { this._texte = v; if (v === '') { this.enfants = []; } }
    };
}
global.document = { documentElement: {}, createElementNS: function (ns, nom) { return noeud(nom); } };
global.getComputedStyle = function () { return { getPropertyValue: function () { return '#000000'; } }; };
require(%(module)s);
var A = window.HPAnalyse;
var textes = function (svg) {
    return svg.enfants.filter(function (e) { return e.nom === 'text'; }).map(function (e) { return e._texte; });
};
var permanent = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
A.enveloppe(permanent, [[42], [38], [51]], [0], NaN, NaN, 'm');
var horaire = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
A.enveloppe(horaire, [[42, 45], [38, 41], [51, 49]], [0, 1], NaN, NaN, 'm');
[permanent, horaire].forEach(function (svg) {
    var liste = textes(svg).join(' | ');
    if (liste.indexOf('seuil') >= 0) { process.exit(1); }
    if (liste.indexOf('NaN') >= 0) { process.exit(2); }
});
""" % {"module": json.dumps(str(RACINE / "static" / "js" / "hp-analyse.js"))}
    subprocess.run(["node", "-e", script], check=True, cwd=RACINE, timeout=30)

@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
def test_sens_de_l_indice_de_confiance():
    """La phrase affichée reprend le barème réel du calcul : points de départ et points retirés."""
    from core.decision_intelligence import build_decision_confidence
    for n in (1, 2, 4):
        indice = build_decision_confidence({"missing_inputs": [f"m{i}" for i in range(n)]}, {}, {}, {})
        script = ("global.window = {}; global.document = { documentElement: {} };"
                  f"require({json.dumps(str(RACINE / 'static' / 'js' / 'hp-analyse.js'))});"
                  f"process.stdout.write(window.HPAnalyse.sensConfiance({json.dumps(indice)}));")
        phrase = subprocess.run(["node", "-e", script], check=True, cwd=RACINE, timeout=30, capture_output=True, text=True, encoding="utf-8").stdout
        depart, _, retire = (int(x) for x in re.findall(r"\d+", phrase))
        assert depart - retire == indice["score"], phrase


def test_galerie_sans_seuil_par_defaut():
    # La galerie lit les seuils de params_used, sans valeur de repli, et le dit quand ils manquent.
    source = (RACINE / "static" / "js" / "hp-galerie.js").read_text(encoding="utf-8")
    for parametre in ("seuil", "seuil_max", "seuil_vitesse_min", "seuil_vitesse_max"):
        assert f"A.nombre(d.p.{parametre}, NaN)" in source
    assert "seuil non défini dans le projet" in source
    for repli in (", 20)", ", 70)", ", 0.3)", ", 2)"):
        assert f"p.seuil{repli}" not in source


def test_galerie_sous_titres_sans_point_interrogation():
    # Les sous-titres de la galerie séparent leurs mesures par « · », jamais par « ? ».
    source = (RACINE / "static" / "js" / "hp-galerie.js").read_text(encoding="utf-8")
    lignes = [ligne for ligne in source.splitlines() if "mesures.push" in ligne or "mesures.join" in ligne]
    assert lignes
    for ligne in lignes:
        assert "?" not in ligne, ligne
        assert "·" in ligne, ligne
    assert "mesures.join(' · ')" in source
    for attendu in ("' ' + d.nomsP + ' · '", "' conduites · '", "' m · '", "' km · '", "' instants'"):
        assert attendu in source
