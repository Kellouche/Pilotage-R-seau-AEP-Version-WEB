"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-19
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
def test_trace_terrain_aligne_sur_seuil_et_pression():
    # Test du tracé : en chaque nœud, l'ordonnée du contour du terrain doit être celle de
    # « terrain + 25 m » décalée de 25 m à l'échelle des ordonnées.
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
var P = window.HPAnalysePiezo;
var chemin = { source: 'R1', target: 'J3', segments: [
    { node_to: 'J1', length_m: 300, head_loss_m: 4 },
    { node_to: 'J2', length_m: 250, head_loss_m: 3 },
    { node_to: 'J3', length_m: 320, head_loss_m: 5 } ] };
var donnees = P.points(chemin, { R1: 185, J1: 172, J2: 168, J3: 160 }, 185, 25);
var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
P.profil(svg, donnees, { chargeSource: 185 });
var chemins = svg.enfants.filter(function (e) { return e.nom === 'path'; });
if (chemins.length < 3) { process.exit(1); }
var terrain = chemins[1].attrs.d, seuil = chemins[2].attrs.d;
function lire(d) {
    var out = [], re = /[ML]([-0-9.]+) ([-0-9.]+)/g, m;
    while ((m = re.exec(d))) { out.push([parseFloat(m[1]), parseFloat(m[2])]); }
    return out;
}
var t = lire(terrain), s = lire(seuil);
var valides = donnees.points.filter(function (p) { return p.terrain !== null && p.terrain !== undefined; });
if (t.length !== s.length || t.length !== valides.length || t.length < 2) { process.exit(2); }
var k = null;
for (var i = 1; i < valides.length && k === null; i++) {
    if (Math.abs(valides[i].seuil - valides[i - 1].seuil) > 1e-9) {
        k = (s[i - 1][1] - s[i][1]) / (valides[i].seuil - valides[i - 1].seuil);
    }
}
if (!(k > 0)) { process.exit(3); }
for (var j = 0; j < t.length; j++) {
    if (Math.abs((t[j][1] - s[j][1]) - 25 * k) > 0.25) { process.exit(4); }
}
""" % {"module": json.dumps(str(RACINE / "static" / "js" / "hp-analyse-piezometrie.js"))}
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
