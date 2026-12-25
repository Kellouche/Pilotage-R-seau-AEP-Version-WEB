"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-19
Date de modification : 2026-12-24
Objet : Infobulles du plan selon le mode de coloration (pression, vitesse, topologie) dans
        hp-carte.js (exécuté par node quand il est disponible) et libellé « Topologie » du bouton
        de bascule de l'atelier (/simulation/<projet>).
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
MODULE_CARTE = json.dumps(str(RACINE / "static" / "js" / "hp-carte.js"))
MODULE_PLANS = json.dumps(str(RACINE / "static" / "js" / "hp-plans.js"))


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
def test_infobulles_du_plan_selon_le_mode():
    script = """
global.window = {};
function noeud(nom) {
    return {
        nom: nom, attrs: {}, enfants: [], _texte: '',
        setAttribute: function (k, v) { this.attrs[k] = String(v); },
        appendChild: function (e) { this.enfants.push(e); return e; },
        get textContent() { return this._texte; },
        set textContent(v) { this._texte = String(v); }
    };
}
global.document = { documentElement: {}, createElementNS: function (ns, nom) { return noeud(nom); } };
var jetons = {
    '--hp-carte-fond': '#0b1220', '--hp-carte-lien': '#3d6a90', '--hp-carte-noeud': '#5d86aa',
    '--hp-carte-jonction': '#35c3cf', '--hp-carte-ok': '#35c3cf', '--hp-carte-warn': '#ffb547',
    '--hp-carte-crit': '#ff6b5e', '--hp-carte-faible': '#4b6b88', '--hp-carte-pompe': '#ffd166',
    '--hp-carte-reservoir': '#f5f8fc'
};
global.getComputedStyle = function () { return { getPropertyValue: function (nom) { return jetons[nom] || '#000000'; } }; };
require(%(module)s);
var C = window.HPCarte;
var reseau = {
    coordinates: { R1: { x: 0, y: 0 }, J1: { x: 100, y: 0 }, J2: { x: 200, y: 0 } },
    nodes: [{ id: 'R1', type: 'tank' }, { id: 'J1', type: 'junction' }, { id: 'J2', type: 'junction' }],
    links: [{ id: 'L1', from: 'R1', to: 'J1', type: 'pipe' }, { id: 'P1', from: 'J1', to: 'J2', type: 'pump' }]
};
var resultats = {
    simulation: {
        node_pressure_stats: { J1: { min: 12.5, max: 34.2 }, J2: { min: 8.4, max: 22.1 } },
        link_velocity_stats: { L1: { max: 1.25 } }
    },
    params_used: { seuil: 10, seuil_max: 60, seuil_vitesse_min: 0.3, seuil_vitesse_max: 2 },
    summary: { worst_node: 'J2' }
};
var modele = C.preparer(reseau, resultats);
function titres(svg) {
    var out = [];
    (function parcourir(e) {
        (e.enfants || []).forEach(function (c) {
            if (c.nom === 'title') { out.push({ id: e.attrs['data-id'], nom: e.nom, texte: c._texte, attrs: e.attrs }); }
            parcourir(c);
        });
    })(svg);
    return out;
}
function parId(liste, id, nom) {
    return liste.filter(function (t) { return t.id === id && t.nom === nom; })[0];
}
function dessiner(mode) {
    var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    C.dessiner(svg, modele, { mode: mode });
    return titres(svg);
}
function verifier(condition, code) { if (!condition) { process.exit(code); } }
var p = dessiner('pression');
verifier(parId(p, 'L1', 'line').texte === 'Conduite L1', 1);
verifier(parId(p, 'P1', 'line').texte === 'Pompe P1', 2);
verifier(parId(p, 'J1', 'circle').texte === 'Nœud J1 · pression au sol 12,5 à 34,2 m', 3);
verifier(parId(p, 'R1', 'rect').texte === 'Réservoir R1', 4);
var v = dessiner('vitesse');
verifier(parId(v, 'L1', 'line').texte === 'Conduite L1 · vitesse max 1,25 m/s', 5);
verifier(parId(v, 'P1', 'line').texte === 'Pompe P1', 6);
verifier(parId(v, 'J1', 'circle').texte === 'Nœud J1', 7);
verifier(parId(v, 'J2', 'circle').texte === 'Nœud J2', 8);
var t = dessiner('neutre');
verifier(parId(t, 'L1', 'line').texte === 'Conduite L1', 9);
verifier(parId(t, 'J1', 'circle').texte === 'Nœud J1', 10);
verifier(t.every(function (x) { return x.texte.indexOf('pression') < 0 && x.texte.indexOf('vitesse') < 0; }), 11);
verifier(parId(t, 'J1', 'circle').attrs.fill === '#35c3cf', 12);
verifier(parId(t, 'L1', 'line').attrs.stroke === '#3d6a90', 13);
verifier(parId(t, 'P1', 'line').attrs.stroke === '#ffd166', 14);
verifier(parId(t, 'R1', 'rect').attrs.fill === '#f5f8fc', 15);
""" % {"module": MODULE_CARTE}
    subprocess.run(["node", "-e", script], check=True, cwd=RACINE, timeout=30)


def test_bouton_topologie_dans_atelier():
    source = (RACINE / "templates" / "simulation_v2" / "_content.html").read_text(encoding="utf-8")
    assert 'data-mode="neutre" aria-pressed="false">Topologie</button>' in source
    assert ">Neutre<" not in source


def test_legende_topologie_distingue_chaque_ouvrage():
    poste = (RACINE / "static" / "js" / "hp-poste.js").read_text(encoding="utf-8")
    assert ("['noeud', 'Nœud de jonction'], ['lien', 'Conduite'], "
            "['pompe', 'Pompe'], ['vanne', 'Vanne'], ['reservoir', 'Réservoir'], ['bache', 'Bâche']]") in poste
    css = (RACINE / "static" / "css" / "hp" / "poste.css").read_text(encoding="utf-8")
    assert ".hp-legende__pastille--lien { width: 16px; height: 3px;" in css
    assert ".hp-legende__pastille--pompe { border-radius: 0; background: var(--hp-carte-pompe);" in css
    tokens = (RACINE / "static" / "css" / "hp" / "tokens.css").read_text(encoding="utf-8")
    assert "--hp-carte-jonction: var(--hp-eau-400);" in tokens
    assert "--hp-carte-pompe: #ffd166;" in tokens
    assert "--hp-carte-reservoir: #f5f8fc;" in tokens
    galerie = (RACINE / "static" / "js" / "hp-galerie-plans.js").read_text(encoding="utf-8")
    assert "couleur: jeton('--hp-carte-jonction')" in galerie


def test_liste_separee_de_la_legende_dans_la_galerie():
    page = (RACINE / "templates" / "outputs_viewer.html").read_text(encoding="utf-8")
    # La légende est avec la figure (sous l'axe des x), la liste des chemins reste dans le panneau.
    zone = page.split('id="galZone"', 1)[1].split('</section>', 1)[0]
    panneau = page.split('id="galPanneau"', 1)[1]
    assert 'id="galLegendeBloc"' in zone and 'id="galListeBloc"' not in zone
    assert 'id="galListeBloc"' in panneau and 'id="galLegendeBloc"' not in panneau
    galerie = (RACINE / "static" / "js" / "hp-galerie.js").read_text(encoding="utf-8")
    assert "liste: $('galListe'), legende: $('galLegende')" in galerie
    assert "legende.querySelectorAll('[data-legende-id]')" in galerie
    assert "$('galLegende').appendChild(legende)" not in galerie
    assert "hauteur: function () { return hauteurCourbe(720); }" in galerie
    profil = (RACINE / "static" / "js" / "hp-galerie-profil.js").read_text(encoding="utf-8")
    assert "liste(opts.liste || opts.legende, opts.legende, tous, i, choisir);" in profil
    assert "typeof opts.hauteur === 'function' ? opts.hauteur() : opts.hauteur" in profil
    css = (RACINE / "static" / "css" / "hp" / "galerie.css").read_text(encoding="utf-8")
    assert "grid-template-columns: repeat(5, minmax(0, 1fr))" in css


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
def test_selection_legende_galerie_mutuellement_exclusive():
    # Dans la galerie, la légende est déplacée de la scène vers le panneau de lecture :
    # cliquer une entrée doit retirer la sélection de toutes les autres.
    script = """
global.window = {};
require(%(module)s);
function entree(id) {
    return {
        attrs: { 'data-legende-id': id }, ecouteurs: {},
        addEventListener: function (type, fn) { this.ecouteurs[type] = fn; },
        getAttribute: function (k) { return this.attrs[k]; },
        setAttribute: function (k, v) { this.attrs[k] = String(v); },
        removeAttribute: function (k) { delete this.attrs[k]; }
    };
}
function trace(id) {
    return {
        attrs: { 'data-id': id },
        getAttribute: function (k) { return this.attrs[k]; },
        setAttribute: function (k, v) { this.attrs[k] = String(v); },
        removeAttribute: function (k) { delete this.attrs[k]; }
    };
}
function verifier(cond, code) { if (!cond) { process.exit(code); } }
var e1 = entree('C1'), e2 = entree('C2');
var liste = { querySelectorAll: function (sel) {
    return sel === '[data-legende-id]' ? [e1, e2].filter(function (e) { return e.attrs['data-legende-id']; }) : [];
} };
// La légende a été déplacée hors de la scène (panneau de lecture de la galerie).
var scene = {
    querySelector: function (sel) { return sel === '[data-role="legende"]' ? liste : null; },
    querySelectorAll: function () { return []; }
};
var t1 = trace('C1'), t2 = trace('C2');
var svg = { querySelectorAll: function (sel) { return sel === 'polyline[data-id]' ? [t1, t2] : []; } };
window.HPPlans.brancherLegende(scene, svg);
e1.ecouteurs.click();
verifier(e1.getAttribute('aria-pressed') === 'true' && !e2.getAttribute('aria-pressed'), 1);
verifier(t1.attrs['stroke-width'] === '5.5' && t2.attrs['stroke-width'] === '3.4', 2);
e2.ecouteurs.click();
verifier(!e1.getAttribute('aria-pressed') && e2.getAttribute('aria-pressed') === 'true', 3);
verifier(t1.attrs['stroke-width'] === '3.4' && t2.attrs['stroke-width'] === '5.5', 4);
e2.ecouteurs.click();
verifier(!e2.getAttribute('aria-pressed') && t2.attrs['stroke-width'] === '3.4', 5);
""" % {"module": MODULE_PLANS}
    subprocess.run(["node", "-e", script], check=True, cwd=RACINE, timeout=30)


def test_galerie_reconnait_toute_source_dans_le_nom_de_la_carte():
    """Un identifiant avec tiret, point ou espace donnait « Scénario : null » et une carte vide."""
    script = r"""
    const fs = require('fs'), assert = require('assert');
    global.window = { HPAnalyse: {}, HPCarte: {}, HPPlans: {}, HPPlanOutils: {}, HPGalerieProfil: { demandeScenario: () => null, texteDemande: () => '', noteEpanet: () => '' } };
    eval(fs.readFileSync('static/js/hp-galerie-plans.js', 'utf8'));
    const g = window.HPGaleriePlans.creer({ plans: () => ({}), donnees: () => null });
    for (const id of ['R-1', 'RV800', 'wNode_4', 'Bâche.2 nord']) {
        assert.ok(g.scenario({ chemin: `cartes/branches_critiques_P_1_source_${id}.png` }).startsWith(`Scénario : ${id} seule`), id);
        assert.ok(g.scenario({ chemin: `cartes/carte_profils_chute_pression_${id}.png` }).includes(`alimentés par ${id}.`), id);
    }
    """
    subprocess.run(["node", "-e", script], check=True, cwd=RACINE, timeout=30)


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
def test_etiquettes_des_chemins_sans_chevauchement():
    """Dix terminaux serrés, écran étroit puis large puis zoom : dans la vue, sans chevauchement, à 11 px."""
    script = """
global.window = {}; const crees = [];
global.document = { createElementNS: (ns, nom) => { const e = { nom, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, remove() {} }; crees.push(e); return e; } };
require(%s);
const textes = Array.from({ length: 10 }, (_, i) => ({ dataset: { tx: 400 + 12 * (i %% 5), ty: 300 + 15 * Math.floor(i / 5) }, textContent: 'BD220' + i + ' 10,4 m', attrs: { fill: 'x' },
    parentNode: { appendChild() {} }, setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k]; }, removeAttribute(k) { delete this.attrs[k]; },
    getComputedTextLength() { return this.textContent.length * 0.55 * this.attrs['font-size']; } }));
const sortie = [];
[[334, 377, [-30, -30, 1060, 860]], [900, 700, [-30, -30, 1060, 860]], [334, 377, [380, 290, 200, 160]]].forEach(([l, h, v]) => {
    const u = 1 / Math.min(l / v[2], h / v[3]);
    window.HPCarte.placerEtiquettes({ viewBox: { baseVal: { x: v[0], y: v[1], width: v[2], height: v[3] } }, getBoundingClientRect: () => ({ width: l, height: h }),
        querySelectorAll: s => s.startsWith('text') ? textes : [] });
    const vues = textes.filter(t => t.attrs.display !== 'none').map(t => { const w = t.getComputedTextLength(), a = { start: 0, middle: 0.5, end: 1 }[t.attrs['text-anchor']]; return [t.attrs.x - a * w, t.attrs.y - 11 * u, w, 13 * u]; });
    let chocs = 0, hors = 0;
    vues.forEach((a, i) => { if (a[0] < v[0] - (l * u - v[2]) / 2 || a[0] + a[2] > v[0] + v[2] + (l * u - v[2]) / 2) { hors++; }
        vues.slice(i + 1).forEach(b => { if (a[0] < b[0] + b[2] && b[0] < a[0] + a[2] && a[1] < b[1] + b[3] && b[1] < a[1] + a[3]) { chocs++; } }); });
    sortie.push([vues.length, chocs, hors, Math.round(textes[0].attrs['font-size'] / u)]);
});
console.log(JSON.stringify({ sortie, rappels: crees.filter(e => e.attrs['data-rappel']).length }));
""" % json.dumps(str(RACINE / "static" / "js" / "hp-carte.js"))
    r = json.loads(subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True, encoding="utf-8", timeout=30).stdout)
    assert [s[1:] for s in r["sortie"]] == [[0, 0, 11]] * 3
    assert all(s[0] >= 8 for s in r["sortie"]) and r["rappels"] > 0
