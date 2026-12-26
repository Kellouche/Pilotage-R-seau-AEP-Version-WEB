"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-26
Date de modification : 2026-12-26
Objet : Sécheresse (ADR 0037) : manque d'eau et nouvel apport vérifiés par un modèle EPANET écrit à la main, pompes qui
        s'arrêtent avec leur source, sources reconnues dans le modèle, accès par organisation, textes de la page.
"""

import base64
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from core.arret_epanet import _FOURNI
from core.arret_ouvrage import ArretImpossible
from core.epanet_interface import charger_reseau
from core.limites_pression import parametres_pda
from core.secheresse import calculer, lire_sources
from tests.test_arret_ouvrage import RESEAU, SANS_TERRAIN, projet  # noqa: F401 (fixture)
from tests.test_route_network_data import _entetes, client_reseau  # noqa: F401 (fixture)

RACINE = Path(__file__).parent.parent
SC2026 = RACINE / 'projects' / 'SC2026-Base' / 'data' / 'SC2026-Base.inp'

# Demande constante de 60 m³/h, sans réservoir. {sources}, {noeuds} et {liens} : ce que chaque essai ajoute.
PLAT = """[JUNCTIONS]
 A 10 0
 B 12 20
 C 25 20
 D 8 20
{noeuds}
[RESERVOIRS]
 S 60
{sources}
[PIPES]
{depart}
 P2 A B 500 150 130 0 Open
 P3 B C 500 100 130 0 Open
 P4 A D 800 100 130 0 Open
{liens}
{autres}
[TIMES]
 Duration 24:00
[OPTIONS]
 Units CMH
 Headloss H-W
[END]
"""
DEPART = ' P1 S A 1000 200 130 0 Open'


def _plat(dossier, nom='plat.inp', **ajouts):
    chemin = dossier / nom
    chemin.write_text(PLAT.format(**{'noeuds': '', 'sources': '', 'depart': DEPART, 'liens': '', 'autres': '', **ajouts}), encoding='utf-8')
    return chemin


def _arguments(inp, **autres):
    return {'inp': str(inp), 'donnees': SANS_TERRAIN, 'seuil': 20, 'pas_s': None, 'sources': ['S'], 'manque': 30, 'plafond': False, 'apport': None, **autres}


def _parts(lu, cas):
    return dict(zip(lu['points'], np.frombuffer(base64.b64decode(lu['cas'][cas]['part']), 'u1'), strict=True))


def _part_epanet(inp, points):
    """Part reçue (%) à la première heure, par un calcul EPANET ordinaire du fichier."""
    pda, w = parametres_pda(str(inp), 20), charger_reseau(str(inp))
    try:
        w.setDemandModel('PDA', pda['pmin'], pda['preq'], pda['pexp'])
        w.openHydraulicAnalysis()
        w.initializeHydraulicAnalysis()
        w.runHydraulicAnalysis()
        rangs = [int(w.api.ENgetnodeindex(p)) for p in points]
        return {p: 100 * w.api.ENgetnodevalue(n, _FOURNI) / 20 for p, n in zip(points, rangs, strict=True)}
    finally:
        w.unload()


@pytest.fixture(scope='module')
def sc2026():
    return calculer(_arguments(SC2026, sources=['RV800'], apport={'point': 'GD4514', 'volume': 1400}))


# ---------- Calcul ----------

@pytest.mark.parametrize('apport', [None, {'point': 'D', 'volume': 240}])
def test_manque_et_apport_comme_dans_un_modele_ecrit_a_la_main(tmp_path, apport):
    """Même question posée autrement : un limiteur écrit dans le fichier, et l'apport comme une demande négative."""
    lu = calculer(_arguments(_plat(tmp_path), apport=apport))
    normal = lu['normal']['sources']['S']
    main = _plat(
        tmp_path, 'main.inp', noeuds=' S1 10 0\n S2 10 0\n' + (' X 8 -10\n' if apport else ''),
        depart=' P0 S S1 1 900 130 0 Open\n P1 S2 A 1000 200 130 0 Open' + ('\n PX X D 1 900 130 0 Open' if apport else ''),
        autres=f'[VALVES]\n V S1 S2 900 FCV {normal * 0.7 / 24} 0',
    )
    attendu, trouve = _part_epanet(main, lu['points']), _parts(lu, 'apport' if apport else 'rien')
    assert min(attendu.values()) < 80
    for p in lu['points']:
        assert trouve[p] == pytest.approx(attendu[p], abs=1.1), 'la page arrondit la part vers le bas'
    if apport:
        assert lu['cas']['apport']['apport'] == pytest.approx(240, abs=0.5)


def test_reseau_sc2026(sc2026):
    n, cas = sc2026['normal'], sc2026['cas']
    assert list(cas) == ['rien', 'conso', 'apport', 'tour'] and sc2026['volume_manquant'] == pytest.approx(0.3 * n['sources']['RV800'], abs=0.1)
    assert (n['moitie'], cas['rien']['moitie'], cas['rien']['pire'], cas['conso']['moitie'], cas['apport']['moitie'], cas['tour']['moitie']) == (0, 69, 28, 0, 0, 205)
    for x in cas.values():
        assert x['fourni'] == pytest.approx(sum(x['sources'].values()) + x['apport'], abs=1), 'sans réservoir, toute l\'eau distribuée est entrée'
        assert x['sources']['RV800'] <= 0.7 * n['sources']['RV800'] + 0.5
    assert sc2026['tour']['possible'] and [s['points'] for s in sc2026['tour']['secteurs']] == [205, 145]


def test_economie_partagee_comme_une_demande_reduite(sc2026):
    """« Réduire la consommation » : la demande de tout le réseau est réduite de l'eau qui manque."""
    parts = _parts(sc2026, 'conso')
    reste = 100 * (1 - sc2026['volume_manquant'] / sc2026['besoin'])
    assert max(parts.values()) == pytest.approx(reste, abs=1) and sc2026['cas']['conso']['pire'] == min(parts.values())


def test_les_autres_sources_compensent_ou_non(tmp_path):
    inp = _plat(tmp_path, sources=' T 58', liens=' P5 T D 1500 150 130 0 Open')
    libre, plafond = calculer(_arguments(inp)), calculer(_arguments(inp, plafond=True))
    normal = libre['normal']['sources']['T']
    assert libre['cas']['rien']['sources']['T'] > normal + 50 and plafond['cas']['rien']['sources']['T'] <= normal + 0.5
    assert plafond['cas']['rien']['fourni'] < libre['cas']['rien']['fourni'] and plafond['demande_faite']['plafond']
    assert not calculer(_arguments(inp, sources=['S', 'T'], plafond=True))['demande_faite']['plafond'], 'plus aucune autre source à plafonner'


def test_pompes_arretees_quand_la_source_n_a_plus_d_eau(tmp_path):
    """Une pompe n'aspire pas l'eau qui manque : elle marche à son débit ordinaire, puis s'arrête."""
    inp = _plat(tmp_path, noeuds=' S0 0 0\n S1 0 0', depart=' P0 S9 S0 10 300 130 0 Open\n P1 S1 A 1000 200 130 0 Open\n PZ S S1 5000 20 130 0 Closed', sources=' S9 1',
                autres='[PUMPS]\n PO S0 S1 HEAD 1\n[CURVES]\n 1 60 60')
    lu = calculer(_arguments(inp, sources=['S9'], manque=50))
    x = lu['cas']['rien']
    assert x['pompes_arretees']['S9'] == pytest.approx(12, abs=0.3) and x['sous_vide'] == []
    assert x['sources']['S9'] == pytest.approx(lu['normal']['sources']['S9'] / 2, rel=0.02) and min(_parts(lu, 'rien').values()) > 40


def test_deux_calculs_identiques_et_modele_intact(tmp_path):
    inp = tmp_path / 'r.inp'
    inp.write_text(RESEAU.format(p2='Open', pompe='HEAD 1', suite='', depart='0:00'), encoding='utf-8')
    avant, a = inp.read_bytes(), _arguments(inp, apport={'point': 'C', 'volume': 50})
    a['sources'] = [lire_sources(a)['sources'][0]['id']]
    assert calculer(a) == calculer(a) and inp.read_bytes() == avant


# ---------- Sources reconnues dans le modèle ----------

def test_source_fermee_source_qui_en_remplit_une_autre_et_demande_negative(tmp_path):
    inp = _plat(tmp_path, noeuds=' E 9 -5', sources=' F 70\n G 90', liens=' PF F C 100 150 130 0 Closed\n PG G S 100 100 130 0 Open\n PE E B 100 100 130 0 Open')
    lu = lire_sources(_arguments(inp))
    assert [s['id'] for s in lu['sources']] == ['S', 'E'] and lu['arrivees'] == ['E'] and lu['sources'][1]['volume'] == pytest.approx(120, abs=0.1)
    assert lu['fermees'] == ['F'] and lu['remplit'] == {'G': ['S']}
    r = calculer(_arguments(inp, sources=['E'], apport={'point': 'F', 'volume': 100}))
    assert r['cas']['rien']['sources']['E'] == pytest.approx(84, abs=0.1) and r['cas']['conso']['sources']['E'] == pytest.approx(84, abs=0.1)
    assert r['apport_ferme'] and r['cas']['apport']['apport'] == pytest.approx(100, abs=0.5)


def test_tour_d_eau_seulement_si_des_secteurs_couvrent_le_reseau(tmp_path):
    boucle = lire_sources(_arguments(_plat(tmp_path, liens=' P5 D C 600 100 130 0 Open')))['tour']
    assert boucle == {'possible': False, 'secteurs': 0, 'points': 0, 'sur': 3}
    assert 'tour' not in calculer(_arguments(_plat(tmp_path, liens=' P5 D C 600 100 130 0 Open')))['cas']
    secteurs = calculer(_arguments(_plat(tmp_path)))['tour']
    assert secteurs['possible'] and {s['conduite'] for s in secteurs['secteurs']} == {'P2', 'P4'}


def test_choix_refuses(tmp_path):
    inp = _plat(tmp_path)
    with pytest.raises(ArretImpossible, match='n\'est pas une source'):
        calculer(_arguments(inp, sources=['A']))
    with pytest.raises(ArretImpossible, match='pas un point'):
        calculer(_arguments(inp, apport={'point': 'S', 'volume': 10}))


def test_aucun_nom_de_reseau_dans_le_code():
    fichiers = ['core/secheresse.py', 'core/sources_reseau.py', 'web_core/web_routes_secheresse.py', 'templates/secheresse.html', 'static/js/hp-secheresse.js', 'static/js/hp-secheresse-textes.js']
    for f in fichiers:
        assert not re.search(r'RV800|wNode|SC2026|AKID|ky9', (RACINE / f).read_text(encoding='utf-8')), f


# ---------- Adresses ----------

DEMANDE = {'sources': ['S'], 'manque': 30, 'plafond': False, 'apport': {'point': 'C', 'volume': 50}}


def test_calcul_par_le_site_sans_rien_ecrire(projet):  # noqa: F811
    client, cles, inp, _ = projet
    dossier = inp.parent.parent
    avant = {p: p.read_bytes() for p in dossier.rglob('*') if p.is_file()}
    sources = client.post('/secheresse/reseau-a/sources', json={}, headers=_entetes(cles['a']))
    assert sources.status_code == 200, sources.get_json()
    demande = {**DEMANDE, 'sources': [sources.get_json()['sources'][0]['id']]}
    lu = client.post('/secheresse/reseau-a/calculer', json=demande, headers=_entetes(cles['a']))
    assert lu.status_code == 200 and set(lu.get_json()['cas']) >= {'rien', 'conso', 'apport'} and lu.get_json()['seuil'] == 25
    assert client.post('/secheresse/reseau-a/calculer', json={**DEMANDE, 'sources': ['inconnue']}, headers=_entetes(cles['a'])).status_code == 422
    assert {p: p.read_bytes() for p in dossier.rglob('*') if p.is_file()} == avant
    (dossier / 'results_core.json').unlink()
    for adresse in ('sources', 'calculer'):
        refus = client.post(f'/secheresse/reseau-a/{adresse}', json=DEMANDE, headers=_entetes(cles['a']))
        assert refus.status_code == 409 and refus.get_json()['reference']['etat'] == 'absente'


def test_demande_mal_formee(projet):  # noqa: F811
    client, cles, *_ = projet
    apports = ['C', {'point': '', 'volume': 5}, {'point': 'C'}, *({'point': 'C', 'volume': v} for v in (0, True, '50', float('nan')))]
    changements = [{'sources': []}, {'sources': 'S'}, {'sources': [1]}, {'manque': 35}, {'manque': 30.0}, {'manque': '30'}, {'plafond': 'oui'}, *({'apport': a} for a in apports)]
    for changement in changements:
        reponse = client.post('/secheresse/reseau-a/calculer', json={**DEMANDE, **changement}, headers=_entetes(cles['a']))
        assert reponse.status_code == 400, changement


def test_autre_organisation_et_page(projet):  # noqa: F811
    client, cles, *_ = projet
    for adresse in ('/secheresse/reseau-a', '/secheresse/reseau-a/reseau', '/secheresse/reseau-a/reference'):
        assert client.get(adresse, headers=_entetes(cles['b'])).status_code == 404
        assert client.get(adresse, headers=_entetes(cles['a'])).status_code == 200
    for adresse in ('sources', 'calculer'):
        assert client.post(f'/secheresse/reseau-a/{adresse}', json=DEMANDE, headers=_entetes(cles['b'])).status_code == 404
    page = client.get('/secheresse/reseau-a', headers=_entetes(cles['a'])).get_data(as_text=True)
    assert '<option value="30" selected>' in page and 'hp-secheresse.js' in page and 'href="/secheresse/reseau-a"' in page


# ---------- Textes ----------

def _textes(lu, expression):
    script = """
global.window = {}; global.atob = function (t) { return Buffer.from(t, 'base64').toString('binary'); };
['arret-moteur', 'secheresse-textes'].forEach(function (f) { require('./static/js/hp-' + f + '.js'); });
var T = window.HPSecheresseTextes, brut = JSON.parse(require('fs').readFileSync(0, 'utf8')), r = brut && T.lire(brut);
process.stdout.write(JSON.stringify(%s));
""" % expression
    sortie = subprocess.run(['node', '-e', script], input=json.dumps(lu), check=True, cwd=RACINE, timeout=30, capture_output=True, encoding='utf-8').stdout
    return json.loads(sortie.replace('\u202f', ' ').replace('\xa0', ' '))


@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_textes_de_la_page(sc2026):
    lu = _textes(sc2026, """{ rien: T.verdict(r, 'rien'), conso: T.verdict(r, 'conso'), n: r.reponses.map(function (c) { return T.compter(r.cas[c]).peu; }), aide: T.aide(r, 'apport'),
        fin: T.conclusion(r), rappel: T.rappel(r), rapport: T.rapport(r, 'tour', 'R', ''), csv: T.csv(r).split('\\r\\n') }""")
    assert lu['rien'].startswith('<h2>Sans rien faire, 69 points reçoivent moins de la moitié de leur eau</h2>')
    assert 'aucun point ne reçoit moins de la moitié de son eau' in lu['conso'] and 'Sans rien faire : 69 points.' in lu['conso']
    assert lu['n'] == [sc2026['cas'][c]['moitie'] for c in ('rien', 'conso', 'apport', 'tour')], 'le plan et la phrase comptent les mêmes points'
    assert re.search(r'n\'en prend que 1 3\d\d m³ par jour, à la pression habituelle', lu['aide']) and lu['fin'].startswith('Plusieurs réponses laissent aussi peu')
    assert lu['rappel'] == '30 % d\'eau en moins à RV800 : 3 173 m³ par jour au lieu de 4 532 m³'
    assert 'Secteurs du tour d\'eau' in lu['rapport'] and 'Une seule journée est calculée' in lu['rapport'] and 'autres sources peuvent' not in lu['rapport']
    assert len(lu['csv']) == len(sc2026['points']) + 1 and lu['csv'][0].count(';') == 5


@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_refus_du_tour_d_eau_et_sources_particulieres():
    lu = _textes(None, """[T.sansTour({ secteurs: 0, points: 0, sur: 9 }), T.sansTour({ secteurs: 1, points: 4, sur: 9 }), T.remplissage({ G: ['S'] }), T.remplissage({}), T.entrees(['E'])]""")
    assert lu[0].endswith('aucun secteur important n\'est alimenté par une seule conduite.') and 'ne couvre que 4 points sur 9' in lu[1]
    assert lu[2:] == ['G n\'alimente aucun abonné : G remplit S.', '', 'E est un point où le modèle fait entrer de l\'eau (demande négative).']
