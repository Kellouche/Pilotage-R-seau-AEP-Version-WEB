"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Lecture automatique des graphes (static/js/hp-lecture.js, exécuté par node) : repère adapté au rôle du
        point, seuil non applicable signalé, anomalies de pression et de vitesse, messages du réseau ; champs
        `desservi` et `ferme` fournis par core/inp_parser.py.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from core.inp_parser import parse_inp_file

RACINE = Path(__file__).resolve().parents[1]
H = list(range(25))
sans_node = pytest.mark.skipif(shutil.which('node') is None, reason='node absent')

RESEAU = {
    'nodes': [{'id': n, 'type': 'junction', 'desservi': n in ('A1', 'A2')} for n in ('A1', 'A2', 'EP', 'SP', 'AV', 'P1')],
    'links': [{'id': 'POMPE', 'from': 'EP', 'to': 'SP', 'type': 'pump'}, {'id': 'V1', 'from': 'AV', 'to': 'P1', 'type': 'valve'},
              {'id': 'C1', 'from': 'A1', 'to': 'A2', 'type': 'pipe'}, {'id': 'CF', 'from': 'A1', 'to': 'P1', 'type': 'pipe', 'ferme': True}],
}


def lire(pressions=None, vitesses=None, heures=H, **plus):
    """{'n': {nœud: lecture}, 'v': {conduite: lecture}, 'r': messages du réseau} pour des séries données."""
    resultats = {'simulation': {'time_hours': heures, 'node_pressure_ts': pressions or {}, 'link_velocity_ts': vitesses or {}},
                 'params_used': {'seuil': 40, 'seuil_max': 120, 'seuil_vitesse_min': 0.5, 'seuil_vitesse_max': 1.5}, **plus}
    script = ("global.window = {};" f"require({json.dumps(str(RACINE / 'static/js/hp-lecture.js'))});"
              "const L = window.HPLecture, e = JSON.parse(require('fs').readFileSync(0, 'utf8')), c = L.preparer(e.reseau, e.resultats), n = {}, v = {}, roles = {};"
              "for (const id in c.pressions) { n[id] = L.pression(c, id); roles[id] = L.role(c, id); }"
              "for (const id in c.vitesses) { v[id] = L.vitesse(c, id); }"
              "process.stdout.write(JSON.stringify({ n, v, r: L.reseau(c), roles }));")
    sortie = subprocess.run(['node', '-e', script], input=json.dumps({'reseau': RESEAU, 'resultats': resultats}), check=True,
                            capture_output=True, text=True, encoding='utf-8', timeout=30).stdout
    return json.loads(sortie)


def codes(lecture):
    return [c['code'] for c in lecture['constats']]


def texte(lecture, code):
    return next(c['texte'] for c in lecture['constats'] if c['code'] == code).replace('\u202f', ' ')


@sans_node
def test_entree_de_pompe_mal_alimentee():
    serie = [4.0] + [-5.0] * 8 + [-7.6] + [3.0] * 11 + [30.0, 32.0, 34.0, 35.0]
    pompes = [{'id': 'POMPE', 'plages': [[0, 24, 'ok']]}, {'id': 'P9', 'plages': [[0, 21, 'ok']]}]
    r = lire({'EP': serie}, ouvrages={'duree_h': 24, 'pompes': pompes, 'reservoirs': []})
    lecture = r['n']['EP']
    assert lecture['titre'] == 'Alimentation de la pompe insuffisante' and lecture['etat'] == 'crit'
    assert codes(lecture) == ['negative', 'seuil_non_applicable', 'saut', 'cycle']
    assert 'de 1 h à 10 h (minimum -7,6 m à 9 h)' in texte(lecture, 'negative')
    assert 'à l\'entrée de la pompe POMPE, sans abonné' in texte(lecture, 'seuil_non_applicable')
    assert '21 h (+27,0 m ; au même moment : arrêt de P9)' in texte(lecture, 'saut')
    assert '35,0 contre 4,0 m' in texte(lecture, 'cycle')
    assert lecture['repere']['min'] == 0 and lecture['repere']['max'] is None   # Infinity en JSON


@sans_node
def test_pompe_arretee_pas_de_cavitation():
    ouvrages = {'duree_h': 24, 'pompes': [{'id': 'POMPE', 'plages': [[12, 24, 'ok']]}], 'reservoirs': []}
    lecture = lire({'EP': [-2.0] * 12 + [6.0] * 13}, ouvrages=ouvrages)['n']['EP']
    assert lecture['titre'] == 'Pression négative' and 'cavitation' not in texte(lecture, 'negative')


@sans_node
@pytest.mark.parametrize('noeud, mots', [('SP', 'à la sortie de la pompe POMPE'), ('AV', "à l'amont de la vanne V1"),
                                         ('P1', "à l'aval de la vanne V1")])
def test_seuil_non_applicable_selon_le_role(noeud, mots):
    lecture = lire({noeud: [150.0] * 25})['n'][noeud]
    assert codes(lecture) == ['seuil_non_applicable'] and lecture['etat'] == 'info'
    assert mots in texte(lecture, 'seuil_non_applicable') and 'faute de pression nominale' in texte(lecture, 'seuil_non_applicable')


@sans_node
def test_pression_nominale_depassee():
    lecture = lire({'SP': [150.0] * 25}, limites_pression={'pn': {'bar': 10, 'limite_m': 102}})['n']['SP']
    assert codes(lecture) == ['pn', 'seuil_non_applicable'] and lecture['etat'] == 'crit'
    assert lecture['repere']['max'] == 102


@sans_node
def test_abonnes_juges_au_seuil_du_projet():
    r = lire({'A1': [50.0] * 25, 'A2': [35.0] * 6 + [130.0] * 19})
    assert r['n']['A1'] == {'titre': 'Pression conforme', 'etat': 'ok', 'constats': [], 'repere': r['n']['A1']['repere']}
    assert codes(r['n']['A2'])[:2] == ['sous_seuil', 'sur_seuil'] and 'seuil_non_applicable' not in codes(r['n']['A2'])
    assert r['roles'] == {'A1': '', 'A2': ''}


@sans_node
def test_demandes_du_calcul_prioritaires_sur_le_modele():
    r = lire({'A1': [10.0] * 25, 'P1': [10.0] * 25}, limites_pression={'non_desservis': ['A1']})
    assert 'seuil_non_applicable' in codes(r['n']['A1']) and codes(r['n']['P1']) == ['sous_seuil']


@sans_node
def test_altitude_fausse_aucun_autre_verdict():
    r = lire({'A1': [272.0] * 25}, limites_pression={'altitudes': {'noeuds': ['A1'], 'autres_m': 173}})
    assert codes(r['n']['A1']) == ['altitude'] and r['r'] == []


@sans_node
def test_variation_reguliere_de_la_demande_sans_fausse_alerte():
    """Un profil horaire normal (marches de tailles voisines, retour au point de départ) ne signale rien."""
    journee = [70, 72, 73, 72, 68, 62, 55, 50, 52, 55, 57, 58, 56, 57, 60, 61, 58, 54, 50, 48, 52, 58, 64, 68, 70]
    assert lire({'A1': [float(x) for x in journee]})['n']['A1']['constats'] == []


@sans_node
def test_marches_repetees_et_calcul_a_un_instant():
    assert codes(lire({'A1': ([60.0] * 3 + [90.0] * 3) * 4 + [60.0]})['n']['A1']) == ['oscillation']
    un = lire({'A1': [-3.0], 'P1': [5.0]}, {'C1': [0.2]}, heures=[0])
    assert "à l'instant simulé (minimum -3,0 m)" in texte(un['n']['A1'], 'negative')
    assert codes(un['n']['P1']) == ['seuil_non_applicable'] and codes(un['v']['C1']) == ['lente']


@sans_node
def test_vitesses():
    def une(v, conduite='C1'):
        return lire(vitesses={conduite: [v] * 25})['v'][conduite]
    assert (codes(une(1.0)), codes(une(0.2)), codes(une(0.0))) == ([], ['lente'], ['nulle'])
    assert codes(une(6.0)) == ['rapide', 'inhabituelle']
    assert une(0.0, 'CF')['titre'] == 'Conduite fermée' and codes(une(0.0, 'CF')) == ['seuil_non_applicable']


@sans_node
def test_toutes_les_pressions_negatives_aux_pompes():
    global RESEAU
    deux = {'nodes': RESEAU['nodes'], 'links': [*RESEAU['links'], {'id': 'P2', 'from': 'AV', 'to': 'SP', 'type': 'pump'}]}
    ancien, RESEAU = RESEAU, deux
    try:
        r = lire({'EP': [-11.0] * 25, 'AV': [-2.0] * 25})
    finally:
        RESEAU = ancien
    assert '2 points, tous à l\'entrée d\'une pompe, jusqu' in r['r'][0]['texte']
    assert '(minimum -11,0 m) :' in texte(r['n']['EP'], 'negative')   # valeur constante : aucune heure à citer


@sans_node
def test_messages_du_reseau():
    r = lire({'A1': [20.0] * 25, 'A2': [60.0] * 25, 'EP': [-11.0] * 25, 'SP': [150.0] * 25}, {'C1': [7.0] * 25, 'CF': [0.0] * 25},
             ouvrages={'duree_h': 24, 'demande_ls': [12.0] * 25})['r']
    assert [m['code'] for m in r] == ['negatives', 'service_min', 'seuil_non_applicable', 'vitesse_inhabituelle', 'fermees', 'demande_constante']
    textes = {m['code']: m['texte'] for m in r}
    assert 'dont 1 à l\'entrée d\'une pompe' in textes['negatives'] and '-11,0 m (EP)' in textes['negatives']
    assert '2 points hors de la plage 40 à 120 m' in textes['seuil_non_applicable']
    assert '1 nœud sur 2 en sort.' in textes['seuil_non_applicable']
    assert lire({'A1': [60.0] * 25}, {'C1': [1.0] * 25})['r'] == []


def test_modele_noeuds_desservis_et_conduites_fermees(tmp_path):
    inp = tmp_path / 'm.inp'
    inp.write_text("""[JUNCTIONS]
 A 10 5
 B 10 0 ;
 C 10 ; sans demande
 D 10 0
 E 10 3
[RESERVOIRS]
 R 50
[PIPES]
 P1 R A 10 100 130 0 Open ;
 P2 A B 10 100 130 0 Closed ;
 P3 B C 10 100 130 0 CV
 P4 C D 10 100 130 0 Open ; closed autrefois
 P5 D E 10 100 130 0 Closed
[STATUS]
 P1 Closed
 P5 Open
[DEMANDS]
 D 0
 D 2
 E 0
""", encoding='utf-8')
    noeuds, liens, _ = parse_inp_file(str(inp))
    assert {n['id'] for n in noeuds if n.get('desservi')} == {'A', 'D'}
    assert {lien['id'] for lien in liens if lien.get('ferme')} == {'P1', 'P2'}


def deriver(pressions, vitesses=None, **plus):
    """Compteurs de la page (hp-resultats-donnees.js) et état des nœuds du plan (hp-carte.js)."""
    resultats = {'simulation': {'time_hours': H, 'node_pressure_ts': pressions, 'link_velocity_ts': vitesses or {},
                                'node_pressure_stats': {n: {'min': min(v), 'max': max(v)} for n, v in pressions.items()},
                                'link_velocity_stats': {n: {'min': min(v), 'max': max(v), 'avg': v[0]} for n, v in (vitesses or {}).items()}},
                 'params_used': {'seuil': 40, 'seuil_max': 120, 'seuil_vitesse_min': 0.5, 'seuil_vitesse_max': 1.5}, **plus}
    modules = ''.join(f"require({json.dumps(str(RACINE / 'static/js' / m))});"
                      for m in ('hp-analyse.js', 'hp-analyse-cartes.js', 'hp-lecture.js', 'hp-resultats-donnees.js', 'hp-carte.js'))
    script = ("global.window = {}; global.document = { documentElement: {} };"
              "global.getComputedStyle = () => ({ getPropertyValue: () => '#000' });" + modules +
              "const e = JSON.parse(require('fs').readFileSync(0, 'utf8')), d = window.HPResultatsDonnees.deriver(e.resultats, e.reseau, window.HPAnalyse, [['', 'I', '', '']]);"
              "const m = window.HPCarte.preparer(e.reseau, e.resultats), ids = l => l.map(x => x.id).sort();"
              "process.stdout.write(JSON.stringify({ horsP: ids(d.horsP), horsA: ids(d.horsA), abonnes: ids(d.abonnes), autres: ids(d.autresP), surP: d.surP, sousA: d.sousA,"
              "pire: (d.pire || {}).id, pireA: (d.pireA || {}).id, maxP: d.maxP, sousV: ids(d.sousV), noms: d.nomsP, plan: Object.fromEntries(m.noeuds.map(n => [n.id, n.e])), bas: m.seuils.bas, haut: m.seuils.haut }));")
    sortie = subprocess.run(['node', '-e', script], input=json.dumps({'reseau': RESEAU, 'resultats': resultats}), check=True,
                            capture_output=True, text=True, encoding='utf-8', timeout=30).stdout
    return json.loads(sortie)


@sans_node
def test_un_point_sans_abonne_n_est_compte_nulle_part_au_seuil_des_abonnes():
    """Compteurs, liste et plan suivent le même jugement que la lecture automatique."""
    pressions = {'A1': [50.0] * 25, 'A2': [130.0] * 25, 'EP': [-3.0] * 25, 'SP': [150.0] * 25, 'P1': [10.0] * 25}
    d = deriver(pressions, {'C1': [0.1] * 25, 'CF': [0.0] * 25})
    assert (d['horsA'], d['abonnes'], d['autres'], d['horsP']) == (['A2'], ['A1', 'A2'], ['EP'], ['A2', 'EP'])
    assert (d['surP'], d['sousA'], d['maxP'], d['pire'], d['pireA'], d['noms']) == (1, 0, 130, 'EP', 'A1', 'nœuds desservis')
    assert d['plan'] == {'A1': 'ok', 'A2': 'warn', 'EP': 'crit', 'SP': 'ok', 'AV': None, 'P1': 'ok'}
    assert d['bas'] == '< 40 m (sans abonné : < 0 m)' and d['haut'] == '> 120 m (abonnés)'
    assert d['sousV'] == ['C1']   # CF est fermée dans le modèle
    lectures = lire(pressions)['n']
    for noeud, etat in d['plan'].items():
        if etat:
            assert (etat == 'ok') == (lectures[noeud]['etat'] in ('ok', 'info')), noeud


@sans_node
def test_pression_nominale_et_altitude_dans_les_compteurs():
    lim = {'pn': {'bar': 10, 'limite_m': 102}, 'altitudes': {'noeuds': ['A2'], 'autres_m': 173}}
    d = deriver({'A1': [50.0] * 25, 'A2': [272.0] * 25, 'SP': [150.0] * 25}, limites_pression=lim)
    assert (d['horsA'], d['abonnes'], d['autres'], d['horsP'], d['maxP']) == ([], ['A1'], ['SP'], ['A2', 'SP'], 50)
    assert d['plan']['A2'] == 'douteux' and d['haut'] == '> 120 m (sans abonné : > PN10)'


@sans_node
def test_sans_aucune_demande_tous_les_noeuds_sont_juges():
    d = deriver({'A1': [10.0] * 25, 'P1': [10.0] * 25}, limites_pression={'non_desservis': ['A1', 'A2', 'EP', 'SP', 'AV', 'P1']})
    assert d['horsA'] == ['A1', 'P1'] and d['noms'] == 'jonctions'


def test_memes_abonnes_que_les_agents(tmp_path):
    """Les pages et les figures écartent exactement les nœuds que l'agent Pression ne juge pas."""
    from core.epanet_interface import charger_reseau
    from core.inp_parser import noeuds_sans_abonne
    from core.network_inventory import as_list, demand_junction_ids

    inp = tmp_path / 'm.inp'
    modele = ("[JUNCTIONS]\n A 10 5\n B 10 0\n C 10 2\n[RESERVOIRS]\n R 50\n[PIPES]\n P1 R A 10 100 130 0 Open\n P2 A B 10 100 130 0 Open\n"
              " P3 B C 10 100 130 0 Open\n[OPTIONS]\n Units LPS\n Headloss H-W\n[END]\n")
    inp.write_text(modele, encoding='utf-8')
    assert noeuds_sans_abonne(inp) == ['B']
    wn = charger_reseau(str(inp))
    try:
        assert set(as_list(wn.getNodeJunctionNameID())) - set(demand_junction_ids(wn)) == {'B'}
    finally:
        wn.unload()
    inp.write_text(modele.replace('10 5', '10 0').replace('10 2', '10 0'), encoding='utf-8')
    assert noeuds_sans_abonne(inp) == []
