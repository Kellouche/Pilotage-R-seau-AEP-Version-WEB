"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Pages à cartes sur toute la largeur de l'écran (ADR 0030) : graphes tracés à la largeur de leur place,
        rappel de l'arrêt en une ligne, plus de largeur plafonnée sur ces pages.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
CSS = RACINE / "static" / "css" / "hp"
sans_node = pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
FAUX_DOM = """
global.window = {};
function noeud(nom) {
    return {
        nom: nom, attrs: {}, children: [], largeur: 0,
        setAttribute: function (k, v) { this.attrs[k] = String(v); }, getAttribute: function (k) { return this.attrs[k]; },
        appendChild: function (e) { this.children.push(e); return e; }, addEventListener: function () {},
        insertBefore: function (e) { this.children.unshift(e); return e; }, getBBox: function () { return { x: 0, y: 0, width: 10, height: 10 }; },
        getBoundingClientRect: function () { return { width: this.largeur }; },
        get textContent() { return this._t || ''; }, set textContent(v) { this._t = v; if (v === '') { this.children = []; } }
    };
}
var suivis = [];
window.ResizeObserver = global.ResizeObserver = function (f) { this.observe = function () { suivis.push(f); }; };
global.document = { documentElement: {}, createElementNS: function (ns, nom) { return noeud(nom); } };
global.getComputedStyle = function () { return { getPropertyValue: function () { return '#000000'; } }; };
"""


def _node(script):
    return json.loads(subprocess.run(["node", "-e", script], check=True, cwd=RACINE, timeout=30, capture_output=True).stdout)


@sans_node
def test_un_graphe_suit_la_largeur_de_sa_place():
    """La largeur du dessin est celle de l'écran : une unité vaut un pixel, les textes ne rétrécissent plus."""
    lu = _node(FAUX_DOM + """
require('./static/js/hp-analyse.js');
var A = window.HPAnalyse, svg = noeud('svg'), sorties = [], vue = function () { return svg.attrs.viewBox.split(' ').map(Number)[2]; };
var heures = Array.from({ length: 25 }, function (_, h) { return h; }), tracer = function () { return A.courbe(svg, heures.map(function (h) { return 10 + h; }), heures, 20, 70, 'm'); };
tracer(); sorties.push(vue());                                   // sans place mesurée : dessin d'origine
[340, 900, 2400].forEach(function (l) { svg.largeur = l; if (!suivis.length) { A.ajuster(svg, tracer); } else { suivis[0](); } sorties.push(vue()); });
var heuresEcrites = function () { return svg.children.filter(function (e) { return / h$/.test(e.textContent); }).length; };
svg.largeur = 300; suivis[0](); var serre = heuresEcrites(); svg.largeur = 900; suivis[0]();
process.stdout.write(JSON.stringify({ largeurs: sorties, suivis: suivis.length, serre: serre, large: heuresEcrites() }));
""")
    assert lu["largeurs"] == [600, 340, 900, 1000]
    assert lu["suivis"] == 1, "un seul observateur par graphe"
    assert (lu["serre"], lu["large"]) == (5, 9), "place serrée : une graduation toutes les 6 h"


@sans_node
def test_la_barre_choisie_le_reste_quand_la_largeur_change():
    lu = _node(FAUX_DOM + """
require('./static/js/hp-analyse.js');
var A = window.HPAnalyse, svg = noeud('svg'); svg.largeur = 300;
A.ajuster(svg, function () { A.barres(svg, [{ id: 'P1', perte: 3 }, { id: 'P2', perte: 1 }], 'm', function () {}); });
svg.children[1].setAttribute('aria-pressed', 'true'); svg.largeur = 500; suivis[0]();
process.stdout.write(JSON.stringify([svg.attrs.viewBox, svg.children.map(function (e) { return e.attrs['aria-pressed']; })]));
""")
    assert lu == ["0 0 500 60", ["false", "true"]]


@sans_node
def test_rappel_de_l_arret_en_une_ligne():
    lu = _node("""
global.window = {}; ['moteur', 'figures', 'textes'].forEach(function (f) { require('./static/js/hp-arret-' + f + '.js'); });
var T = window.HPArretTextes, c = function (id) { return { genre: 'conduite', id: id }; };
process.stdout.write(JSON.stringify([
    T.rappel({ a: 6, b: 12 }, [c('GD379')], 'Travaux prévus'), T.rappel({ a: 20, b: 44, inconnue: true }, [c('A'), c('B')], 'Panne ou casse'),
    T.rappel({ a: 22, b: 30 }, ['A', 'B', 'C', 'D', 'E'].map(c), 'Étude')]));
""")
    assert lu[0] == "Travaux prévus : conduite GD379, de 6 h à 12 h"
    assert lu[1] == "Panne ou casse : conduite A et conduite B, à partir de 20 h, fin inconnue"
    assert "conduite C et 2 autres ouvrages, de 22 h à 6 h" in lu[2]


def test_pages_a_cartes_sans_largeur_plafonnee():
    for page in ("arret_ouvrage.html", "qualite_modele.html"):
        assert "{% block content_class %}hp-content--full{% endblock %}" in (RACINE / "templates" / page).read_text(encoding="utf-8")
    corps = re.search(r"\.hp-res-corps \{([^}]*)\}", (CSS / "resultats.css").read_text(encoding="utf-8")).group(1)
    assert "max-width" not in corps
