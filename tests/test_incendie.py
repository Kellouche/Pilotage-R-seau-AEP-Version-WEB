"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-26
Date de modification : 2026-12-26
Objet : Incendie (ADR 0035) : débit disponible vérifié par un calcul EPANET écrit autrement, réservoir qui se vide, effet
        sur les autres points, accès par organisation, textes de la page.
"""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from core import incendie
from core.arret_ouvrage import ArretImpossible
from core.epanet_interface import charger_reseau
from core.incendie import jonctions, verifier
from core.limites_pression import parametres_pda
from tests.test_arret_ouvrage import RESEAU, SANS_TERRAIN, projet  # noqa: F401 (fixture)
from tests.test_route_network_data import _entetes, client_reseau  # noqa: F401 (fixture)

RACINE = Path(__file__).parent.parent
SC2026 = RACINE / 'projects' / 'SC2026-Base' / 'data' / 'SC2026-Base.inp'


def _verifier(inp, poteaux, **autres):
    return verifier({'inp': str(inp), 'donnees': SANS_TERRAIN, 'seuil': 20, 'pas_s': None, 'poteaux': poteaux, 'debit': 60, 'duree': 2, 'pression': 10,
                     'debut': None, **autres})


@pytest.fixture(scope='module')
def sc2026():
    return _verifier(SC2026, ['GD3518', 'GD3638'])


def test_debits_et_effet_sur_sc2026(sc2026):
    faible, fort = sc2026['poteaux']
    assert sc2026['debut'] == sc2026['pointe'] == 10
    assert not faible['tenu'] and faible['debit_mini'] == pytest.approx(5.98, abs=0.05) and fort['debit_mini'] == pytest.approx(31.48, abs=0.05)
    assert faible['pression_mini'] == pytest.approx(10, abs=0.01)
    e = fort['effets']
    assert (e['avant'], e['total'], e['autres']) == (273, 326, 349), 'le total comprend le cas normal, le poteau n\'est pas compté'
    assert e['total'] == e['avant'] + e['nouveaux_bas'] + e['nouveaux_sec'] and e['avec'] < e['sans']


def test_mesure_a_l_heure_et_incendie_simule_concordent(sc2026):
    """Sans réservoir, les deux calculs indépendants donnent le même débit."""
    for x in sc2026['poteaux']:
        assert min(x['disponible'][10:12]) == pytest.approx(x['debit_mini'], abs=0.05)
        assert sc2026['carte'][sc2026['points'].index(x['id'])] == pytest.approx(x['debit_mini'], abs=0.1) if x['id'] in sc2026['points'] else True


def test_debit_pris_par_une_demande_ordinaire_laisse_la_pression_voulue(sc2026):
    pda, w = parametres_pda(str(SC2026), 20), charger_reseau(str(SC2026))
    try:
        api = w.api
        w.setDemandModel('PDA', pda['pmin'], pda['preq'], pda['pexp'])
        m3h = 3.6 if w.getFlowUnits() == 'LPS' else 1
        api.ENaddpattern('UN')
        api.ENsetpattern(int(api.ENgetpatternindex('UN')), [1.0], 1)
        api.ENaddnode('F', 0)
        api.ENaddlink('L', 1, 'GD3638', 'F')
        f, lien, n = int(api.ENgetnodeindex('F')), int(api.ENgetlinkindex('L')), int(api.ENgetnodeindex('GD3638'))
        for propriete, valeur in ((0, 300.0), (1, 1.0), (2, 0.01), (3, 0.0)):
            api.ENsetlinkvalue(lien, propriete, valeur)
        api.ENsetnodevalue(f, 0, api.ENgetnodevalue(n, 0) - 500)   # très bas : sa demande est toujours servie en entier
        api.ENadddemand(f, sc2026['poteaux'][1]['disponible'][10] / m3h / (api.ENgetoption(4) or 1), 'UN', '')
        api.ENopenH()
        api.ENinitH(10)
        while int(api.ENrunH()) < 10 * 3600:
            api.ENnextH()
        assert api.ENgetnodevalue(n, 11) == pytest.approx(10, abs=0.05)
        api.ENcloseH()
    finally:
        w.unload()


def _reseau(dossier, modele=None):
    chemin = dossier / 'r.inp'
    chemin.write_text((modele or RESEAU).format(p2='Open', pompe='HEAD 1', suite='', depart='0:00'), encoding='utf-8')
    return chemin


def test_reservoir_qui_se_vide_avant_la_fin(tmp_path):
    """Un réservoir de 12 m³ donne le débit au début, pas pendant toute la durée : le verdict suit l'incendie simulé."""
    petit = """[JUNCTIONS]
 A 0 1
[RESERVOIRS]
 S 30
[TANKS]
 T 40 2 0 3 2.8 0
[PIPES]
 P1 S A 5000 60 130 0 CV
 P2 T A 50 200 130 0 Open
[TIMES]
 Duration 24:00
 Hydraulic Timestep 0:15
[OPTIONS]
 Units CMH
 Headloss H-W
[END]
"""
    inp = tmp_path / 'petit.inp'
    inp.write_text(petit, encoding='utf-8')
    lu = _verifier(inp, ['A'], debut=0)
    x = lu['poteaux'][0]
    assert x['disponible'][0] > 60 and not x['tenu'] and x['debit_mini'] < 30 and 12 < x['volume'] < 60


def test_modele_intact_et_choix_refuses(tmp_path, monkeypatch):
    inp = _reseau(tmp_path)
    avant = inp.read_bytes()
    lu = _verifier(inp, ['C', 'A'], debut=23, duree=2)   # A n'a pas de demande : un poteau peut quand même y être
    assert inp.read_bytes() == avant and [x['id'] for x in lu['poteaux']] == ['C', 'A'] and 'A' not in lu['points']
    assert all(len(x['disponible']) == 24 for x in lu['poteaux'])
    with pytest.raises(ArretImpossible, match='pas un point'):
        _verifier(inp, ['S'])
    monkeypatch.setattr(incendie, 'BUDGET_S', 0)
    with pytest.raises(ArretImpossible, match='au plus 1 poteau à la fois'):
        _verifier(inp, ['C', 'D'])


def test_carte_abandonnee_sur_un_reseau_trop_grand(tmp_path, monkeypatch):
    monkeypatch.setattr(incendie, 'BUDGET_CARTE_S', 0)
    lu = _verifier(_reseau(tmp_path), ['C'])
    assert lu['carte'] is None and lu['poteaux'][0]['disponible'][0] is not None


def test_jonctions_seulement(tmp_path):
    lu = jonctions(_reseau(tmp_path))
    assert set(lu['jonctions']) == {'A', 'B', 'C', 'D'} and {o['genre'] for o in lu['ouvrages']} == {'source', 'reservoir'}


# ---------- Adresses ----------

DEMANDE = {'poteaux': ['C'], 'debit': 60, 'duree': 2, 'pression': 10}


def test_verification_par_le_site_sans_rien_ecrire(projet):  # noqa: F811
    client, cles, inp, ecrire = projet
    dossier = inp.parent.parent
    avant = {p: p.read_bytes() for p in dossier.rglob('*') if p.is_file()}
    lu = client.post('/incendie/reseau-a/verifier', json=DEMANDE, headers=_entetes(cles['a']))
    assert lu.status_code == 200, lu.get_json()
    assert lu.get_json()['poteaux'][0]['id'] == 'C' and lu.get_json()['seuil'] == 25
    assert {p: p.read_bytes() for p in dossier.rglob('*') if p.is_file()} == avant
    (dossier / 'results_core.json').unlink()
    refus = client.post('/incendie/reseau-a/verifier', json=DEMANDE, headers=_entetes(cles['a']))
    assert refus.status_code == 409 and refus.get_json()['reference']['etat'] == 'absente'


@pytest.mark.parametrize('changement', [
    {'poteaux': []}, {'poteaux': 'C'}, {'poteaux': [1]}, {'poteaux': [str(k) for k in range(31)]}, {'debit': 0}, {'debit': '60'}, {'debit': True},
    {'debit': float('nan')}, {'duree': 7}, {'duree': 1.5}, {'pression': 51}, {'pression': None},
])
def test_demande_mal_formee(projet, changement):  # noqa: F811
    client, cles, *_ = projet
    assert client.post('/incendie/reseau-a/verifier', json={**DEMANDE, **changement}, headers=_entetes(cles['a'])).status_code == 400


def test_autre_organisation_et_page(projet):  # noqa: F811
    client, cles, *_ = projet
    for adresse in ('/incendie/reseau-a', '/incendie/reseau-a/reseau', '/incendie/reseau-a/reference'):
        assert client.get(adresse, headers=_entetes(cles['b'])).status_code == 404
        assert client.get(adresse, headers=_entetes(cles['a'])).status_code == 200
    assert client.post('/incendie/reseau-a/verifier', json=DEMANDE, headers=_entetes(cles['b'])).status_code == 404
    page = client.get('/incendie/reseau-a', headers=_entetes(cles['a'])).get_data(as_text=True)
    assert 'value="60"' in page and 'hp-incendie.js' in page and 'inDebut' not in page and 'href="/incendie/reseau-a"' in page


# ---------- Textes ----------

@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_textes_de_la_page(sc2026):
    script = """
global.window = {}; global.atob = function (t) { return Buffer.from(t, 'base64').toString('binary'); };
['arret-moteur', 'arret-figures', 'incendie-textes'].forEach(function (f) { require('./static/js/hp-' + f + '.js'); });
var T = window.HPIncendieTextes, r = T.lire(JSON.parse(require('fs').readFileSync(0, 'utf8')), {}), x = r.poteaux[1];
process.stdout.write(JSON.stringify({ v: T.verdict(r), e: T.titreEffet(r, x), d: T.detailEffet(r, x), q: T.quand(r, x), ordre: r.parFaiblesse.map(function (p) { return p.id; }), classes: r.poteaux.map(function (p) { return p.classe; }),
    rapport: T.rapport(r, 'R', ''), debits: [59.96, 7523, 0, 16.92, null].map(T.debit), csv: T.csv(r).split('\\r\\n').length }));
"""
    lu = json.loads(subprocess.run(['node', '-e', script], input=json.dumps(sc2026), check=True, cwd=RACINE, timeout=30, capture_output=True, encoding='utf-8').stdout)
    propre = lambda t: t.replace('\u202f', ' ').replace('\xa0', ' ')   # noqa: E731
    assert lu['v']['titre'] == 'Aucun des 2 poteaux ne donne 60 m³/h pendant 2 h' and 'Le plus faible est GD3518 : 5,9 m³/h au plus' in lu['v']['suite']
    assert 'vérifié seul' in lu['v']['suite'] and lu['rapport'].count('de 10 h à 12 h') == 1
    assert lu['e'] == 'Incendie au poteau GD3638 : 326 autres points mal desservis au lieu de 273'
    assert 'ajoute 53 points mal desservis, tous sous 20 m' in lu['d'] and lu['q'].endswith('si l\'incendie commence entre 3 h et 4 h.')
    assert lu['ordre'] == ['GD3518', 'GD3638'] and lu['classes'] == ['peu', 'moitie'] and lu['csv'] == 3
    assert [propre(d) for d in lu['debits']] == ['59,9 m³/h', 'plus de 500 m³/h', '0 m³/h', '16,9 m³/h', 'non calculé']
    assert np.isclose(sum(sc2026['poteaux'][1]['effets'][c] for c in ('nouveaux_sec', 'nouveaux_bas')), 53)
