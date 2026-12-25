"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Trajet de l'eau et ligne piézométrique (ADR 0018) sur un petit réseau : charges d'EPANET, pompe, vanne au diamètre
        fictif, conduite fermée, eau qui ne remonte jamais une charge, bilan exact, point le plus défavorable ; même
        trajet côté serveur (core/trajet_eau.py) et côté page (hp-trajet.js).
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from core.trajet_eau import Trajets

RACINE = Path(__file__).resolve().parents[1]
JS = RACINE / 'static' / 'js'

# R (bâche) → pompe → A → B → vanne → C ; T (réservoir) → B par une conduite plus lente ; D fermé ; E sans abonné.
NOEUDS = [
    {'id': 'R', 'type': 'reservoir', 'head': 100.0}, {'id': 'T', 'type': 'tank', 'elevation': 140.0},
    {'id': 'P0', 'type': 'junction', 'elevation': 95.0, 'desservi': False}, {'id': 'A', 'type': 'junction', 'elevation': 110.0, 'desservi': True},
    {'id': 'B', 'type': 'junction', 'elevation': 112.0, 'desservi': True}, {'id': 'B2', 'type': 'junction', 'elevation': 112.0, 'desservi': False},
    {'id': 'C', 'type': 'junction', 'elevation': 105.0, 'desservi': True}, {'id': 'D', 'type': 'junction', 'elevation': 100.0, 'desservi': True},
]
LIENS = [
    {'id': 'L0', 'from': 'R', 'to': 'P0', 'type': 'pipe', 'length': 10, 'diameter': 300},
    {'id': 'POMPE', 'from': 'P0', 'to': 'A', 'type': 'pump'},
    {'id': 'L1', 'from': 'B', 'to': 'A', 'type': 'pipe', 'length': 1000, 'diameter': 200},   # sens du modèle inverse de l'eau
    {'id': 'LT', 'from': 'T', 'to': 'B', 'type': 'pipe', 'length': 4000, 'diameter': 200},
    {'id': 'VANNE', 'from': 'B', 'to': 'B2', 'type': 'valve'},
    {'id': 'L2', 'from': 'B2', 'to': 'C', 'type': 'pipe', 'length': 500, 'diameter': 100},
    {'id': 'F', 'from': 'A', 'to': 'D', 'type': 'pipe', 'length': 50, 'diameter': 100, 'ferme': True},
]
# Deux instants : pompe en marche, puis arrêtée (B n'est plus alimenté que par T).
PRESSIONS = {'R': [0, 0], 'T': [5, 4], 'P0': [4, 5], 'A': [45, 28], 'B': [30, 28], 'B2': [15, 10], 'C': [18, 12], 'D': [0, 0]}
VITESSES = {'L0': [1, 0], 'POMPE': [0, 0], 'L1': [1, 0], 'LT': [0.5, 0.5], 'VANNE': [0, 0], 'L2': [0.8, 0.6], 'F': [0, 0]}
SIM = {'time_hours': [0, 1], 'node_pressure_ts': PRESSIONS, 'link_velocity_ts': VITESSES}
POMPES = {'POMPE': [[0, 0.9, 1]]}


@pytest.fixture
def trajets():
    return Trajets(NOEUDS, LIENS, SIM, POMPES)


def test_charges_epanet_pompe_et_vanne(trajets):
    t = trajets.trajet('C', 0)
    assert [p['noeud'] for p in t['points']] == ['R', 'P0', 'A', 'B', 'B2', 'C']
    assert [p['charge'] for p in t['points']] == [100, 99, 155, 142, 127, 123]   # cote + pression, jamais une soustraction
    assert t['points'][2]['charge'] > t['points'][1]['charge']                    # la pompe fait monter la ligne
    assert t['longueur'] == 1510 and t['source'] == 'R'


def test_pompe_arretee_et_conduite_fermee(trajets):
    assert trajets.trajet('C', 1)['source'] == 'T'
    assert trajets.trajet('D', 0) is None      # derrière une conduite fermée, aucune eau n'arrive
    assert trajets.trajet('A', 1) is None      # la pompe est arrêtée et l'eau immobile


def test_marche_inconnue_lue_sur_la_conduite():
    sans_plages = Trajets(NOEUDS, LIENS, SIM)
    assert sans_plages.trajet('A', 0)['source'] == 'R'
    assert sans_plages.trajet('A', 1) is None


def test_l_eau_ne_remonte_jamais(trajets):
    for i in (0, 1):
        for cible in ('A', 'B', 'C'):
            t = trajets.trajet(cible, i)
            for a, b in zip(t['points'], t['points'][1:], strict=False) if t else ():
                assert b['type_lien'] == 'pump' or b['charge'] <= a['charge'] + 0.01


def test_plus_defavorable(trajets):
    t = trajets.plus_defavorable({'P0', 'B2'})
    assert (t['cible'], t['heure']) == ('C', 1)   # D est plus bas mais aucune eau n'y arrive
    assert trajets.plus_defavorable({'P0', 'B2', 'C'})['cible'] == 'B'


def test_serie_absente_sans_erreur():
    assert Trajets(NOEUDS, LIENS, {'time_hours': [0]}).plus_defavorable(set()) is None


@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_meme_trajet_dans_la_page(trajets):
    donnees = {'reseau': {'nodes': NOEUDS, 'links': LIENS}, 'r': {
        'simulation': SIM, 'params_used': {'seuil': 20, 'seuil_max': 70, 'seuil_vitesse_min': 0.3, 'seuil_vitesse_max': 2},
        'ouvrages': {'duree_h': 1, 'pompes': [{'id': k, 'plages': v} for k, v in POMPES.items()]}}}
    script = "global.window = {};" + "".join(
        f"require({json.dumps(str(JS / f))});" for f in ('hp-analyse.js', 'hp-lecture.js', 'hp-trajet.js', 'hp-analyse-piezometrie.js', 'hp-chemins.js')) + f"const x = {json.dumps(donnees)};" + """
const T = window.HPTrajet, P = window.HPAnalysePiezo, lecture = window.HPLecture.preparer(x.reseau, x.r), m = T.preparer(x.reseau, x.r, lecture);
const n = window.HPChemins.preparer({ r: x.r, lecture: lecture, heures: [0, 1] }, x.reseau);
const seuils = { min: 20, max: 70 }, sortie = {};
['A', 'B', 'C', 'D'].forEach(c => [0, 1].forEach(i => { const t = T.trajet(m, null, c, i); sortie[c + i] = t && t.points.map(p => [p.id, p.charge, p.terrain]); }));
const t = T.trajet(m, null, 'C', 0), impose = T.trajet(m, 'T', 'C', 0);
console.log(JSON.stringify({ fichiers: [0, 1].map(i => window.HPChemins.nomFichier('Mon projet', m, T.trajet(m, 'T', 'C', i), '.png')), trajets: sortie, bilan: P.bilan(t).map(c => [c.signe, c.valeur]), pertes: P.pertes(t, 2).map(l => l.id), phrase: P.phrase(m, t, seuils),
    sources: [0, 1].map(i => T.sources(m, 'C', i).map(s => s.id)), impose: impose.source, top: T.defavorables(m, 5).map(e => [e.id, e.i]),
    parSource: ['R', 'T'].map(s => T.defavorables(m, 5, s).map(e => [e.id, e.min, e.source])), un: T.defavorables(m, 1, 'T').length, lignes: P.tableau(t).lignes.length,
    note: window.HPChemins.indicateurs(n, seuils), sansSeries: window.HPChemins.preparer({ r: x.r, lecture: lecture, heures: [] }, x.reseau) }));
"""
    r = json.loads(subprocess.run(['node', '-e', script], check=True, capture_output=True, text=True, encoding='utf-8', timeout=30).stdout)
    for cle, points in r['trajets'].items():
        t = trajets.trajet(cle[0], int(cle[1]))
        assert points == ([[p['noeud'], p['charge'], p['terrain']] for p in t['points']] if t else None), cle
    # Le terrain n'est connu qu'aux jonctions : ni sous une bâche (niveau d'eau), ni sous un réservoir (radier).
    types = {n['id']: n['type'] for n in NOEUDS}
    assert all((p[2] is None) == (types[p[0]] != 'junction') for points in r['trajets'].values() if points for p in points)
    # Image PNG : un nom par chemin et par heure, accepté par Windows.
    assert r['fichiers'] == ['Mon_projet_ligne_piezometrique_T_C_0_h.png', 'Mon_projet_ligne_piezometrique_T_C_1_h.png']
    # Départ + pompes − conduites − vannes − altitude = pression.
    assert r['bilan'] == [['', 100], ['+', 56], ['−', 18], ['−', 15], ['−', 105], ['=', 18]]
    assert r['pertes'] == ['L1', 'L2'] and r['lignes'] == 6
    assert r['phrase']['etat'] == 'crit' and 'sous le minimum de 20 m' in r['phrase']['texte']
    assert r['sources'] == [['R', 'T'], ['T']] and r['impose'] == 'T'
    assert r['top'][0] == ['C', 1] and 'D' not in [e[0] for e in r['top']]
    # Choix par source : ses seuls chemins critiques (arrivée sous 20 m), le plus bas d'abord, jamais ceux d'une autre source.
    for s, liste in zip(['R', 'T'], r['parSource'], strict=True):
        assert all(x[2] == s and x[1] < 20 for x in liste) and [x[1] for x in liste] == sorted(x[1] for x in liste)
    assert r['parSource'][1][0][0] == 'C' and r['un'] == 1
    # Note : une ligne par point défavorable, puis les pertes du premier trajet ; rien sans séries horaires.
    assert [e[0] for e in r['top']] == [x['libelle'].split()[2] for x in r['note'][:-1]] and r['sansSeries'] is None
    premier, pertes = r['note'][0], r['note'][-1]
    assert premier['libelle'].startswith('Pression · C à 1 h, depuis T')
    assert (premier['valeur'], premier['critere'], premier['etat'], premier['mot']) == ('12,0 m', '≥ 20 m', 'crit', 'Hors critère')
    assert pertes['libelle'].startswith('Perte de charge dans les conduites · de T à C, dont ') and pertes['etat'] == 'neutre'
