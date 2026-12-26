"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-26
Date de modification : 2026-12-26
Objet : Compléments des sorties graphiques : rugosité et matériau lus dans le modèle (ADR 0033), linéaire par vitesse,
        diamètre et matériau, part des nœuds par durée sous la pression minimale, chemin du nœud le plus défavorable,
        conduite à tenir quand un point n'est pas alimenté.
"""
import json
import re
import subprocess
from pathlib import Path

import pytest

from core.inp_parser import formule_perte, parse_inp_file

JS = Path(__file__).resolve().parents[1] / "static" / "js"
PREPARER = """
global.window = {};
const jeton = n => n, fr = (v, n) => Number(v).toFixed(n || 0).replace('.', ',');
const classes = [[0, '0 h'], [6, "jusqu'à 6 h"], [12, '6 à 12 h'], [Infinity, 'plus de 12 h']].map(c => ({ max: c[0], libelle: c[1], jeton: c[1] }));
window.HPAnalyse = { fr, texte: String, classesDuree: () => classes, rangDuree: h => classes.findIndex(c => h <= c.max), _outils: { valeurCourte: v => String(v).replace('.', ','), jeton } };
window.HPLecture = { heure: h => h + ' h' };
window.HPPlanOutils = { pasRond: () => 20 };
require(%s);
const D = window.HPGalerieDetails;
""" % json.dumps(str(JS / "hp-galerie-details.js"))


def _node(corps):
    sortie = subprocess.run(["node", "-e", PREPARER + "console.log(JSON.stringify((() => {" + corps + "})()));"], check=True,
                            capture_output=True, text=True, encoding="utf-8", timeout=30)
    return json.loads(sortie.stdout)


def _modele(tmp_path, options, conduites):
    chemin = tmp_path / "essai.inp"
    chemin.write_text("[JUNCTIONS]\nA 10 1\nB 12 1\n[RESERVOIRS]\nR 50\n[PIPES]\n" + conduites + "\n[OPTIONS]\n" + options + "\n[END]\n",
                      encoding="utf-8")
    return str(chemin)


@pytest.mark.parametrize("description, attendu", [
    ("PEHD PN16 posé en 2012", "PEHD"), ("main;ductile iron;1980", "Fonte ductile"), ("Fonte grise", "Fonte"), ("PVC 110", "PVC"),
    ("Amiante ciment", "Amiante-ciment"), ("Acier revêtu", "Acier"), ("Piquage RV 800", None), ("", None),
])
def test_materiau_lu_seulement_s_il_est_nomme(tmp_path, description, attendu):
    chemin = _modele(tmp_path, "UNITS LPS\nHEADLOSS H-W", f"P1 R A 100 200 130 0 Open ;{description}")
    lien = next(x for x in parse_inp_file(chemin)[1] if x["id"] == "P1")
    assert lien.get("materiau") == attendu and lien["rugosite"] == 130


def test_rugosite_de_darcy_en_millimetres_quelle_que_soit_l_unite(tmp_path):
    conduite = "P1 R A 100 8 0.5 0 Open ;"
    for options, attendu in (("UNITS LPS\nHEADLOSS D-W", 0.5), ("UNITS GPM\nHEADLOSS D-W", 0.1524), ("UNITS GPM\nHEADLOSS H-W", 0.5)):
        assert parse_inp_file(_modele(tmp_path, options, conduite))[1][0]["rugosite"] == pytest.approx(attendu)
    assert formule_perte(_modele(tmp_path, "UNITS LPS", conduite)) == "H-W"   # défaut d'EPANET
    assert formule_perte(_modele(tmp_path, "UNITS LPS\nHeadloss c-m", conduite)) == "C-M"


def test_lineaire_trois_repartitions_du_meme_total():
    r = _node("""
        const liens = [[50, 1000, 100, 'PVC'], [100, 2000, 140, 'Fonte'], [300, 3000, 140, ''], [NaN, 500, NaN, 'PVC']]
            .map(l => ({ diametre: l[0], longueur: l[1], rugosite: l[2], materiau: l[3] }));
        const vus = x => { const r = D.lineaire({ liens: x, repartitionV: [{ libelle: 'v', n: x.length, valeur: 6.5 }] }, { formule_perte: 'H-W' });
            return { titres: r.groupes.map(g => g.titre), totaux: r.groupes.map(g => +g.lignes.reduce((t, l) => t + l.valeur, 0).toFixed(3)), noms: r.groupes.map(g => g.lignes.map(l => l.libelle)), note: r.note }; };
        return [vus(liens), vus(liens.map(l => Object.assign({}, l, { materiau: '' })))];""")
    nomme, muet = r
    assert nomme["titres"][-1] == "Par matériau" and nomme["noms"][2] == ["Fonte", "PVC", "Non indiqué"]
    assert nomme["noms"][1] == ["DN 50 et moins", "DN 100", "DN 300 et plus", "Diamètre absent"]
    assert muet["titres"][-1] == "Par rugosité (coefficient de Hazen-Williams)" and muet["noms"][2] == ["100", "140", "Rugosité absente"]
    assert "ne nomme pas le matériau" in muet["note"]
    assert nomme["totaux"] == muet["totaux"] == [6.5, 6.5, 6.5]


def test_classes_de_diametre_identiques_au_plan_d_arret():
    """ADR 0029 : une couleur désigne la même classe sur les deux écrans."""
    lire = lambda nom: re.findall(r"\[(\d+|Infinity), '(DN [^']+)'", (JS / nom).read_text(encoding="utf-8"))   # noqa: E731
    assert len(lire("hp-galerie-details.js")) == 6 and lire("hp-galerie-details.js") == lire("hp-arret-plan.js")


def test_part_des_noeuds_par_duree_sous_la_pression_minimale():
    r = _node("""
        const c = D.classesDurees({ totalH: 24, abonnes: [0, 0, 3, 6, 9, 24, 24, 24].map(h => ({ sous: h })) });
        return { n: c.map(x => x.n), pct: c.map(x => x.pct), texte: D.classesTexte(c), instant: D.classesDurees({ totalH: 0, abonnes: [{ sous: NaN }] }) };""")
    assert r["n"] == [2, 2, 1, 3] and sum(r["pct"]) == 100
    assert r["texte"].startswith("jamais (0 h) : 25") and r["instant"] == []


def test_chemin_du_noeud_le_plus_defavorable():
    r = _node("""
        const t = n => ({ points: Array.from({ length: n }, (_, i) => ({ id: 'N' + i })) });
        return [D.cheminHtml(t(3)), D.cheminHtml(t(30)), D.cheminTexte(t(3))];""")
    assert r[0] == '<p class="gal-trajet"><strong>N0</strong> → N1 → <strong>N2</strong></p>'
    assert "Voir les 30 points" in r[1] and r[1].count("N15") == 1
    assert r[2] == "Chemin de l'eau : N0 → N1 → N2."


def test_point_non_alimente_dit_quoi_faire_a_chacun():
    r = _node("""
        const ch = { cible: 'B', source: 'S', heure: 10, seule: false, modePDA: false, points: [{ pression_m: 30 }, { pression_m: 8 }], pire: { i: 1, segment: 'C1', perte: 14.4, longueur: 0.172 } };
        const ctx = { reseau: { links: [{ id: 'C1', type: 'pipe', diameter: 70 }] }, demande: { multiplicateur: 1.5, courbe: Array(24).fill(2) } };
        return [D.conseil(ch, ctx), D.conseil(Object.assign({}, ch, { seule: true, points: [{ pression_m: 30 }, { pression_m: -1742 }], pire: { i: 1, segment: 'C1', perte: 1772, longueur: 0.172 } }), ctx), D.conseil(Object.assign({}, ch, { heure: NaN, pire: null }), {})];""")
    ensemble, seule, sans = ({"tout": k["sens"] + " ".join(" ".join(x) for x in k["faire"]), **k} for k in r)
    for k in (ensemble, seule, sans):
        assert [x[0] for x in k["faire"]] == ["Exploitant", "Bureau d'études", "Débit réellement livré"]
        assert "NaN" not in k["tout"] and "undefined" not in k["tout"]
    # Toutes les sources ouvertes : la source n'est pas mise en cause, la demande et la conduite le sont.
    assert "Toutes les sources sont ouvertes" in ensemble["sens"] and ensemble["titre"].endswith("B à 10 h")
    assert "coefficient 3" in ensemble["tout"] and "conduite C1 (DN 70, 14,4 m" in ensemble["tout"] and "sur 172 m" in ensemble["tout"]
    assert "seule, les autres sources fermées" in seule["sens"] and "secours" in seule["tout"]
    # Perte sans réalité physique (pression aval impossible) : la conduite est nommée, aucun chiffre n'est donné.
    assert "conduite C1 (DN 70), la plus forte perte" in seule["tout"] and "1772" not in seule["tout"]
    assert sans["titre"].endswith("B")


def test_element_choisi_ramene_dans_la_vue_agrandie():
    """La liste des interventions et la visée des plans amènent l'élément à l'écran ; un simple clic n'est pas pris pour un glisser."""
    lire = lambda nom: (JS / nom).read_text(encoding="utf-8")   # noqa: E731
    assert "svg.hpOutils.montrer(etendue(svg, choisi))" in lire("hp-galerie-interventions.js")
    assert "svg.hpOutils.montrer([[cx, cy]])" in lire("hp-carte.js")
    appui, bouge = lire("hp-plan-outils.js").split("addEventListener('pointerdown'")[1].split("addEventListener('pointermove'")
    assert "setPointerCapture" not in appui and "setPointerCapture" in bouge
