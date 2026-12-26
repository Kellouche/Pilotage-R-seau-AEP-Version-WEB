"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Arrêt d'ouvrage (ADR 0028) : effet mesuré sur SC2026-Base, fermeture tenue malgré les commandes du modèle,
        accord avec un calcul EPANET écrit autrement, pompe relancée après le retour de l'eau, simulation normale
        exigée, accès par organisation.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from core import arret_ouvrage
from core.arret_epanet import ReseauArretable
from core.arret_ouvrage import ArretImpossible, _manque_par_jour, analyser, choisir, comparer, inventaire
from core.epanet_interface import charger_reseau
from core.processus_epanet import ErreurTache
from tests.test_route_network_data import _entetes, client_reseau  # noqa: F401 (fixture)
from web_core import web_routes_arret
from web_core.reference_normale import _defaut

SC2026 = Path(__file__).parent.parent / 'projects' / 'SC2026-Base' / 'data' / 'SC2026-Base.inp'
PDA = {'pmin': 0.0, 'preq': 20.0, 'pexp': 0.5}
SANS_TERRAIN = {'mesures': [], 'ignorees': [], 'consommateurs': [], 'caler': False, 'profil': []}

# Deux sources de charge différente, un réservoir, une pompe à puissance constante, une vanne et un clapet.
RESEAU = """[JUNCTIONS]
 A 10 0
 B 10 0
 C 30 40
 D 32 20
[RESERVOIRS]
 S 20
[TANKS]
 T 60 3 0.5 5 12 0
[PIPES]
 P1 S A 500 300 130 0 Open
 P2 B C 800 250 130 0 {p2}
 P3 C T 600 200 130 0 Open
 P4 C D 300 150 130 0 Open
 double C D 300 150 130 0 Closed
[PUMPS]
 A A B {pompe}
[CURVES]
 1 100 60
[PATTERNS]
 1 1 1 1 1
 marche 1 1 1 1 1 1 1 1 0.95
{suite}
[TIMES]
 Duration 24:00
 Hydraulic Timestep 1:00
 Pattern Timestep 1:00
 Start ClockTime {depart}
[OPTIONS]
 Units CMH
 Headloss H-W
[COORDINATES]
 S 0 0
 A 500 0
 B 510 0
 C 1310 0
 D 1610 0
 T 1310 600
[END]
"""


def _reseau(tmp_path, pompe='HEAD 1', suite='', p2='Open', depart='0:00', nom='reseau.inp'):
    chemin = tmp_path / nom
    chemin.write_text(RESEAU.format(pompe=pompe, suite=suite, p2=p2, depart=depart), encoding='utf-8')
    return chemin


def _comparer(inp, type_arret, ouvrages, debut, duree, **autres):
    return comparer({'inp': str(inp), 'donnees': SANS_TERRAIN, 'type': type_arret, 'ouvrages': ouvrages, 'debut': debut, 'duree': duree, 'seuil': 20, **autres})


# ---------- Effet mesuré sur SC2026-Base : valeurs de la maquette validée, contrôlées par des calculs séparés ----------

@pytest.mark.parametrize('ouvrages,debut,duree,sec,passe,aggrave,perdu', [
    (['conduite:GD379'], 6, 6, 1, 53, 135, 59.2),
    (['conduite:GD379', 'conduite:GD376'], 6, 6, 15, 53, 133, 83.4),
    (['conduite:GD379', 'conduite:GD376'], 22, 6, 14, 152, 27, 54.7),
    (['conduite:GD5049'], 20, 10, 145, 0, 0, 669.6),
    (['source:RV800'], 6, 2, 350, 0, 0, 357.0),
])
def test_effet_d_un_arret(ouvrages, debut, duree, sec, passe, aggrave, perdu):
    r = _comparer(SC2026, 'travaux', ouvrages, debut, duree)
    t = r['totaux']
    assert r['nombre_points'] == 350 and r['suites'] == 0
    assert (t['sec'], t['passe'], t['aggrave']) == (sec, passe, aggrave)
    assert t['perdu'] == pytest.approx(perdu, abs=0.06) and t['sans'] - t['avec'] == pytest.approx(t['perdu'])
    assert len(r['touches']) == sec + passe + aggrave


def test_panne_selon_la_duree_et_meilleur_creneau():
    r = _comparer(SC2026, 'panne', ['conduite:GD503877'], 8, 24)
    assert r['totaux']['perdu'] == pytest.approx(2787.2, abs=0.1)
    assert [d['duree'] for d in r['durees']] == [1, 2, 3, 4, 6, 8, 12, 16, 20, 24]
    seize = next(d for d in r['durees'] if d['duree'] == 16)
    assert seize['sec'] == 205 and seize['perdu'] == pytest.approx(1945.0, abs=0.1)
    deux = ['conduite:GD379', 'conduite:GD376']
    c = _comparer(SC2026, 'travaux', deux, 6, 6, heures=list(range(24)))['creneaux']
    assert [x['debut'] for x in c] == list(range(24))
    assert c[1]['sec'] == 14 and c[1]['perdu'] == pytest.approx(35.2, abs=0.06) and c[6]['perdu'] == pytest.approx(83.4, abs=0.06)
    assert min(c, key=lambda x: (x['sec'], round(x['perdu'], 1)))['debut'] == 1


def test_creneaux_par_lots_puis_estimation(monkeypatch):
    """Une recherche longue s'arrête après chaque lot et reprend où elle en était, avec les mêmes valeurs."""
    ouvrage = ['conduite:GD379']
    entier = _comparer(SC2026, 'travaux', ouvrage, 6, 6, heures=[0, 13, 23])['creneaux']
    monkeypatch.setattr(arret_ouvrage, 'CRENEAUX_LOT_S', 1e-6)
    lots, reste = [], [0, 13, 23]
    while reste:
        lots += _comparer(SC2026, 'travaux', ouvrage, 6, 6, heures=reste)['creneaux']
        reste = reste[1:]
        assert len(lots) == 3 - len(reste)
    assert lots == [pytest.approx(x) for x in entier]
    monkeypatch.setattr(arret_ouvrage, 'CRENEAUX_AUTO_S', 0)
    seul = _comparer(SC2026, 'travaux', ouvrage, 6, 6, creneaux=True)['creneaux']
    assert set(seul) == {'estime_s'} and seul['estime_s'] >= 0


def test_etude_classe_les_ouvrages_arretes_un_par_un():
    r = _comparer(SC2026, 'etude', ['conduite:GD379', 'conduite:GD136', 'conduite:GD5049'], 8, 4)
    assert [(x['cle'], x['sec']) for x in r['etude']] == [('conduite:GD5049', 145), ('conduite:GD136', 9), ('conduite:GD379', 1)]
    seul = _comparer(SC2026, 'travaux', ['conduite:GD136'], 8, 4)['totaux']
    assert r['etude'][1]['perdu'] == pytest.approx(seul['perdu'], abs=1e-3)


# ---------- Fermeture tenue, puis reprise ----------

@pytest.mark.parametrize('lien,reglages', [
    ('A', {'suite': '[CONTROLS]\n LINK A OPEN IF NODE T BELOW 4.9\n LINK A CLOSED IF NODE T ABOVE 5\n'}),
    ('A', {'suite': '[RULES]\nRULE 1\nIF TANK T LEVEL BELOW 4.9\nTHEN PUMP A STATUS IS OPEN\n'}),
    ('A', {'pompe': 'HEAD 1 PATTERN marche'}),
    ('P4', {'suite': '[CONTROLS]\n LINK P4 CLOSED AT TIME 5\n LINK P4 OPEN AT TIME 9\n'}),
    ('P2', {'p2': 'CV'}),
])
def test_rien_ne_rouvre_un_ouvrage_arrete(tmp_path, lien, reglages):
    with ReseauArretable(_reseau(tmp_path, **reglages), PDA, [lien]) as r:
        r.demande_selon_pression()
        sans = r.calculer(24)
        avec = r.calculer(24, [lien], 7, 12)
        encore = r.calculer(24)
    assert sans.debit[lien][9:12].max() > 1
    assert avec.debit[lien][7:12].max() < 0.05
    assert avec.debit[lien][12:].max() > 1, 'l\'ouvrage reprend après la remise en service'
    assert np.allclose(avec.debit[lien][:7], sans.debit[lien][:7])
    assert np.allclose(encore.fourni, sans.fourni) and np.allclose(encore.debit[lien], sans.debit[lien])


def test_ouvrage_ferme_par_le_modele_a_la_reouverture_reste_ferme(tmp_path):
    inp = _reseau(tmp_path, suite='[CONTROLS]\n LINK P4 CLOSED AT TIME 10\n LINK P4 OPEN AT TIME 15\n')
    with ReseauArretable(inp, PDA, ['P4']) as r:
        r.demande_selon_pression()
        r.calculer(24)
        debit = r.calculer(24, ['P4'], 8, 12).debit['P4']
    assert debit[8:15].max() < 0.05 and debit[15:].min() > 1


def test_accord_avec_des_commandes_horaires_ecrites_dans_le_fichier(tmp_path):
    inp = _reseau(tmp_path)
    with ReseauArretable(inp, PDA, ['P3']) as r:
        r.demande_selon_pression()
        r.calculer(24)
        avec, points = r.calculer(24, ['P3'], 8, 12), list(r.points)
    temoin = tmp_path / 'temoin.inp'
    texte = inp.read_text(encoding='utf-8').replace('[OPTIONS]', '[OPTIONS]\n Demand Model PDA\n Required Pressure 20\n Pressure Exponent 0.5')
    temoin.write_text(texte.replace('[END]', '[CONTROLS]\n LINK P3 CLOSED AT TIME 8\n LINK P3 OPEN AT TIME 12\n[REPORT]\n[END]'), encoding='utf-8')
    wn = charger_reseau(str(temoin))
    try:
        series = wn.getComputedHydraulicTimeSeries(['Pressure', 'DemandDelivered'])
        rangs = [[str(n) for n in wn.getNodeNameID()].index(p) for p in points]
    finally:
        wn.unload()
    heures = [int(np.flatnonzero(np.array(series.Time) == h * 3600)[0]) for h in range(24)]
    if len(series.Time) == 25:   # aucun pas intermédiaire : comparaison directe
        assert np.allclose(np.array(series.DemandDelivered)[heures][:, rangs], avec.fourni, atol=1e-2)
    assert np.allclose(np.array(series.Pressure)[heures][:, rangs][8:12], avec.pression[8:12], atol=1e-2)


def test_pompe_privee_d_eau_relancee_au_retour_de_l_eau(tmp_path):
    inp = _reseau(tmp_path, pompe='POWER 8')
    with ReseauArretable(inp, PDA, ['P1', 'A']) as r:
        r.demande_selon_pression()
        sans = r.calculer(36)
        avec = r.calculer(36, ['P1'], 8, 12)
    assert avec.debit['A'][8:12].max() < 0.05
    assert avec.debit['A'][13] == pytest.approx(sans.debit['A'][13], rel=0.5) and avec.debit['A'][13] > 1


@pytest.mark.parametrize('puissance,liens', [('POWER 8', ['P1']), ('POWER 20', ['P1']), ('POWER 20', ['P2', 'P3']), ('POWER 3', ['P2', 'P3'])])
def test_pompe_calee_relancee_des_la_premiere_heure(tmp_path, puissance, liens):
    """Décrite par sa seule puissance, une pompe pourrait rester « ouverte » à débit nul après la remise en service."""
    with ReseauArretable(_reseau(tmp_path, pompe=puissance), PDA, [*liens, 'A']) as r:
        r.demande_selon_pression()
        sans = r.calculer(24).debit['A']
        avec = r.calculer(24, liens, 8, 12).debit['A']
    assert avec[8:12].max() < 0.05
    assert (avec[12:] > 0.5 * sans[12:]).all() and avec[-1] == pytest.approx(sans[-1], rel=0.1)


@pytest.mark.parametrize('liens', [['P1'], ['P2', 'P3']])
def test_clapet_apres_la_pompe_ne_bloque_pas_la_reprise(tmp_path, liens):
    """Le clapet laisse passer l'eau dans le sens de la pompe : la reprise est la même qu'avec une conduite."""
    debits = []
    for p2 in ('Open', 'CV'):
        with ReseauArretable(_reseau(tmp_path, pompe='POWER 20', p2=p2, nom=f'{p2}.inp'), PDA, [*liens, 'A']) as r:
            r.demande_selon_pression()
            r.calculer(24)
            debits.append(r.calculer(24, liens, 8, 12).debit['A'])
    assert debits[1] == pytest.approx(debits[0], abs=0.1) and debits[1][12:].min() > 1


def test_conduite_d_un_reservoir_plein_reste_ouverte(tmp_path):
    """EPANET arrête l'eau devant un réservoir plein : ce n'est pas une commande, la conduite est rendue ouverte."""
    with ReseauArretable(_reseau(tmp_path), PDA, ['P3']) as r:
        r.demande_selon_pression()
        debit = r.calculer(24).debit['P3']
        assert debit[0] > 10 and debit[-1] < 0.05 and all(ouvert for x in r.repos.values() for ouvert, _ in x.values())


def test_modele_qui_se_vide_seul_signale():
    jours = SimpleNamespace(demande=np.full((36, 2), 10.0), fourni=np.concatenate([np.full((24, 2), 10.0), np.full((12, 2), 8.0)]))
    assert _manque_par_jour(jours, 36) == pytest.approx({'premier': 0, 'lendemain': 0.2}) and _manque_par_jour(jours, 24) is None


PEU_D_ESSAIS = '[OPTIONS]\n Trials 2\n Unbalanced Continue 0\n'


def _sans_arret(chemin, heures=24):
    with ReseauArretable(chemin, PDA, []) as reseau:
        reseau.demande_selon_pression()
        return reseau.calculer(heures)


def test_instant_sans_equilibre_repris_avec_plus_d_essais(tmp_path, monkeypatch):
    attendu = _sans_arret(_reseau(tmp_path))
    repris = _sans_arret(_reseau(tmp_path, suite=PEU_D_ESSAIS, nom='peu.inp'))
    assert not attendu.douteuses | attendu.ecartees | repris.douteuses | repris.ecartees
    assert repris.fourni == pytest.approx(attendu.fourni, rel=0.01)
    assert repris.pression == pytest.approx(attendu.pression, abs=0.3)
    monkeypatch.setattr('core.arret_epanet.AMORTISSEMENTS', ())
    assert _sans_arret(_reseau(tmp_path, suite=PEU_D_ESSAIS, nom='sans.inp')).douteuses   # sans la reprise, l'essai ne prouverait rien


def test_instant_sans_equilibre_non_compte(tmp_path, monkeypatch):
    inp = _reseau(tmp_path)
    inp.write_text(inp.read_text(encoding='utf-8').replace('Hydraulic Timestep 1:00', 'Hydraulic Timestep 0:15'), encoding='utf-8')
    attendu, calcul = _sans_arret(inp), ReseauArretable._equilibrer

    def rate(reseau):   # toute l'heure 7 et le premier quart de l'heure 5
        instant = calcul(reseau)[0]
        return instant, instant // 3600 != 7 and instant != 5 * 3600

    monkeypatch.setattr(ReseauArretable, '_equilibrer', rate)
    lu = _sans_arret(inp)
    assert (lu.ecartees, lu.douteuses) == ({5}, {7})
    assert lu.demande == pytest.approx(attendu.demande)          # l'heure reste entière
    assert (lu.pression[5] >= attendu.pression[5]).all()
    assert lu.pression[7] == pytest.approx(attendu.pression[7])


def test_sous_zero_metre_la_pression_vaut_zero():
    """Point privé d'eau une partie de l'heure : EPANET donne une pression négative, qui ne décrit plus rien."""
    d = np.full((1, 2), 10.0)
    sans = SimpleNamespace(pression=np.array([[-5.0, 30.0]]), demande=d, fourni=np.array([[3.0, 10.0]]))
    avec = SimpleNamespace(pression=np.array([[-60.0, 25.0]]), demande=d, fourni=np.array([[3.0, 10.0]]))
    t = analyser(sans, avec, 0, 1, 20)['totaux']
    assert t['min_avec'] == {'pression': 0.0, 'point': 0, 'heure': 0}
    assert (t['sec'], t['passe'], t['aggrave']) == (0, 0, 0)


def test_reseau_a_reservoir_observe_apres_la_remise_en_service(tmp_path):
    inp = _reseau(tmp_path)
    avant = inp.read_bytes()
    r = _comparer(inp, 'travaux', ['pompe:A'], 8, 10)
    assert r['suites'] == 24 and len(r['par_heure']) == 42 and r['totaux']['sec'] == 2
    assert inp.read_bytes() == avant


def test_heure_d_horloge_du_modele(tmp_path):
    """Le modèle commence à 6 h : un arrêt à 4 h tombe à la 22e heure du calcul."""
    r = _comparer(_reseau(tmp_path, depart='6:00'), 'travaux', ['conduite:P4'], 4, 2)
    assert (r['depart'], r['debut_calcul']) == (6, 22)
    assert r['par_heure'][22]['avec'] < r['par_heure'][22]['sans'] - 1
    assert r['par_heure'][21]['avec'] == pytest.approx(r['par_heure'][21]['sans'], abs=1e-3)


# ---------- Ouvrages proposés ----------

def test_inventaire(tmp_path):
    lu = inventaire(_reseau(tmp_path))
    o = {x['cle']: x for x in lu['ouvrages']}
    assert o['conduite:double']['arrete'] and not o['conduite:P4']['arrete']
    assert o['reservoir:T']['liens'] == ['P3'] and o['source:S']['liens'] == ['P1'] and o['pompe:A']['de'] == 'A'
    assert 'jonction:A' not in o and lu['reserves'] == 1 and lu['metres_par_unite'] == pytest.approx(1)
    sc = inventaire(SC2026)
    assert [x['arrete'] for x in sc['ouvrages'] if x['genre'] == 'source'] == [False, True]
    assert sc['metres_par_unite'] == pytest.approx(1, abs=0.02)


def test_conduite_fermee_qu_une_commande_ouvre_reste_proposee(tmp_path):
    lu = inventaire(_reseau(tmp_path, suite='[CONTROLS]\n LINK double OPEN AT TIME 6\n'))
    assert not next(x for x in lu['ouvrages'] if x['id'] == 'double')['arrete']


@pytest.mark.parametrize('type_arret,cles,texte', [
    ('travaux', ['conduite:double'], 'déjà à l\'arrêt'), ('travaux', ['conduite:absente'], 'n\'existe pas'), ('travaux', [], 'au moins un'),
    ('source', ['conduite:P4'], 'sources'), ('autre', ['conduite:P4'], 'type'), ('etude', [f'conduite:{i}' for i in range(51)], 'au plus 50'),
])
def test_choix_refuses(tmp_path, type_arret, cles, texte):
    with pytest.raises(ArretImpossible, match=re.escape(texte)):
        choisir(_reseau(tmp_path), type_arret, cles)


# ---------- Simulation normale exigée ----------

def _resultats(inp, **meta):
    return {'project_info': {'scenario': 'NORMAL', 'timestamp': '2026-12-25T10:00:00', 'inp_mtime': os.path.getmtime(inp)},
            'params_used': {'seuil': 25.0}, 'summary': {}, 'simulation_metadata': {'pattern': {'id': 'MODELE'}, 'pas_calcul': {'pas_s': 3600}, **meta}}


@pytest.fixture
def projet(client_reseau, monkeypatch, tmp_path):  # noqa: F811
    """Projet « reseau-a » avec un modèle et une simulation normale valable."""
    client, cles = client_reseau
    monkeypatch.chdir(tmp_path)
    dossier = tmp_path / 'projects' / 'reseau-a'
    (dossier / 'data').mkdir(parents=True)
    inp = _reseau(dossier / 'data')
    fichier = dossier / 'results_core.json'

    def ecrire(resultats):
        fichier.write_text(json.dumps(resultats), encoding='utf-8')
    ecrire(_resultats(inp))
    return client, cles, inp, ecrire


def _reference(client, cles):
    return client.get('/arret/reseau-a/reference', headers=_entetes(cles['a'])).get_json()['reference']


def test_reference_valable_puis_modele_change(projet):
    client, cles, inp, _ = projet
    lue = _reference(client, cles)
    assert lue['etat'] == 'valable' and lue['seuil'] == 25 and lue['pas_s'] == 3600
    os.utime(inp, (1, 1))
    lue = _reference(client, cles)
    assert lue['etat'] == 'perimee' and 'modèle a changé' in lue['raison']


@pytest.mark.parametrize('meta,infos,texte', [
    ({'modification_debit': {'x': 1}}, {}, 'modification de débit'), ({'pattern': {'id': 'URBAIN'}}, {}, 'profil de demande'),
    ({'pattern': {'id': 'BASE'}}, {}, 'ancienne version'), ({}, {'scenario': 'POINTE'}, 'autre demande'),
])
def test_simulation_qui_n_est_pas_le_cas_normal(projet, meta, infos, texte):
    client, cles, inp, ecrire = projet
    resultats = _resultats(inp, **meta)
    resultats['project_info'].update(infos)
    ecrire(resultats)
    lue = _reference(client, cles)
    assert lue['etat'] == 'perimee' and texte in lue['raison']


def test_donnees_terrain_modifiees_apres_la_simulation(projet):
    client, cles, inp, _ = projet
    terrain = inp.parent.parent / 'inputs' / 'daily'
    terrain.mkdir(parents=True)
    (terrain / 'reglages_terrain.json').write_text('{}', encoding='utf-8')
    os.utime(terrain / 'reglages_terrain.json', (4e9, 4e9))
    assert 'données terrain' in _reference(client, cles)['raison']


def test_projet_sans_simulation_puis_reglages_proposes(projet):
    client, cles, inp, _ = projet
    (inp.parent.parent / 'results_core.json').unlink()
    lue = _reference(client, cles)
    assert lue['etat'] == 'absente'
    refus = client.post('/arret/reseau-a/comparer', json={'type': 'travaux', 'ouvrages': ['conduite:P4'], 'debut': 6, 'duree': 2}, headers=_entetes(cles['a']))
    assert refus.status_code == 409 and refus.get_json()['reference']['etat'] == 'absente'


def test_demonstration_livree_avec_ses_resultats():
    resultats = {'project_info': {'scenario': 'NORMAL', 'inp_mtime': 1}, 'simulation_metadata': {'pattern': {'id': 'BASE'}}}
    assert _defaut('SC2026-Base', resultats, None, SC2026) == ''


# ---------- Adresses ----------

DEMANDE = {'type': 'travaux', 'ouvrages': ['conduite:P4'], 'debut': 6, 'duree': 2}


def test_comparaison_par_le_site_sans_rien_ecrire(projet):
    client, cles, inp, _ = projet
    dossier = inp.parent.parent
    avant = {p: p.read_bytes() for p in dossier.rglob('*') if p.is_file()}
    lu = client.post('/arret/reseau-a/comparer', json=DEMANDE, headers=_entetes(cles['a']))
    assert lu.status_code == 200, lu.get_json()
    assert lu.get_json()['seuil'] == 25 and lu.get_json()['totaux']['sec'] == 1
    assert {p: p.read_bytes() for p in dossier.rglob('*') if p.is_file()} == avant


@pytest.mark.parametrize('changement', [
    {'type': 'x'}, {'ouvrages': []}, {'ouvrages': 'conduite:P4'}, {'ouvrages': [1]}, {'debut': 24}, {'debut': '6'}, {'duree': 0}, {'duree': 25}, {'debut': True},
])
def test_demande_mal_formee(projet, changement):
    client, cles, *_ = projet
    assert client.post('/arret/reseau-a/comparer', json={**DEMANDE, **changement}, headers=_entetes(cles['a'])).status_code == 400


def test_messages_d_echec(projet, monkeypatch):
    client, cles, *_ = projet
    refus = client.post('/arret/reseau-a/comparer', json={**DEMANDE, 'ouvrages': ['conduite:double']}, headers=_entetes(cles['a']))
    assert refus.status_code == 422 and 'déjà à l\'arrêt' in refus.get_json()['error']

    def echouer(*_a, **_k):
        raise ErreurTache('KeyError', 'E:/secret/chemin')
    monkeypatch.setattr(web_routes_arret, 'executer', echouer)
    refus = client.post('/arret/reseau-a/comparer', json=DEMANDE, headers=_entetes(cles['a']))
    assert refus.status_code == 500 and 'secret' not in refus.get_data(as_text=True)


def test_recherche_du_creneau_par_le_site(projet):
    client, cles, *_ = projet
    adresse = '/arret/reseau-a/creneaux'
    lu = client.post(adresse, json={**DEMANDE, 'heures': [5, 6]}, headers=_entetes(cles['a']))
    assert lu.status_code == 200 and [x['debut'] for x in lu.get_json()['creneaux']] == [5, 6]
    for corps in ({**DEMANDE}, {**DEMANDE, 'heures': []}, {**DEMANDE, 'heures': [24]}, {**DEMANDE, 'heures': [1, 1]}, {**DEMANDE, 'heures': ['1']},
                  {**DEMANDE, 'heures': [1], 'type': 'panne'}):
        assert client.post(adresse, json=corps, headers=_entetes(cles['a'])).status_code == 400
    assert client.post(adresse, json={**DEMANDE, 'heures': [5]}, headers=_entetes(cles['b'])).status_code == 404


def test_projet_d_une_autre_organisation_introuvable(projet):
    client, cles, *_ = projet
    for adresse in ('/arret/reseau-a', '/arret/reseau-a/ouvrages', '/arret/reseau-a/reference'):
        assert client.get(adresse, headers=_entetes(cles['b'])).status_code == 404
    assert client.post('/arret/reseau-a/comparer', json=DEMANDE, headers=_entetes(cles['b'])).status_code == 404


def test_page_et_menu(projet):
    client, cles, *_ = projet
    page = client.get('/arret/reseau-a', headers=_entetes(cles['a']))
    texte = page.get_data(as_text=True)
    assert page.status_code == 200 and 'id="arret"' in texte and 'hp-arret.js' in texte
    ouvrages = client.get('/arret/reseau-a/ouvrages', headers=_entetes(cles['a'])).get_json()
    assert ouvrages['reference']['etat'] == 'valable' and len(ouvrages['ouvrages']) == 8


@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_un_seul_decompte_des_points_touches():
    """Le total avec l'arrêt comprend le cas normal : il est la somme des couleurs de la seconde carte, à la période comme à chaque heure."""
    r = _comparer(SC2026, 'travaux', ['conduite:GD379', 'conduite:GD376'], 6, 6)
    script = """
        global.window = {};
        ['moteur', 'figures', 'textes'].forEach(f => require('./static/js/hp-arret-' + f + '.js'));
        const r = window.HPArret.lire(JSON.parse(require('fs').readFileSync(0)), { cles: [], type: 'travaux' }), T = window.HPArretTextes;
        const heures = []; for (let k = r.a; k < r.f; k++) { heures.push([r.compterEffets(k), r.compterSansArret(k), r.compter(0, k), r.compter(1, k), r.bilan(k), r.compterInchanges(k)]); }
        const b = r.bilan('periode');
        console.log(JSON.stringify([r.compterEffets('periode'), r.touches.length, r.compterSansArret('periode'), [T.malDesservis(b.total, b.sec), T.somme(b), T.detailler(r, b), T.phrases(r).titre, T.tableau(r), [T.malDesservis(5, 5), T.malDesservis(1, 1), T.malDesservis(0, 0), T.detailler(r, { nouveaux: 53, nouveauxSec: 0, nouveauxBas: 53 }), T.detailler(r, { nouveaux: 1, nouveauxSec: 1, nouveauxBas: 0 }), T.detailler(r, {})]], b, heures,
            window.HPArret.meilleur([{ debut: 0, sec: 2, perdu: 1 }, { debut: 1, sec: 1, perdu: 9.04 }, { debut: 2, sec: 1, perdu: 9.01 }])]));
    """
    sortie = subprocess.run(['node', '-e', script], check=True, cwd=Path(__file__).parent.parent, timeout=30, capture_output=True, input=json.dumps(r).encode()).stdout
    effet, touches, normal, textes, b, heures, mieux = json.loads(sortie)
    t = r['totaux']
    assert (effet['sec'], effet['passe'], effet['aggrave']) == (t['sec'], t['passe'], t['aggrave']) and touches == t['sec'] + t['passe'] + t['aggrave']
    assert sum(effet.values()) == sum(normal) == 350 and normal[2] == t['sec_sans'] and normal[1] + normal[2] == t['bas_sans']
    assert mieux == 1 and b['avant'] == t['bas_sans'] and b['total'] == t['bas_avec'] + t['remonte'] and b['sec'] >= t['sec_avec']
    assert b['nouveauxSec'] + b['dejaSec'] == t['sec'] and b['nouveauxBas'] == t['passe'] and b['dejaBas'] == t['aggrave']
    total, somme, detail, titre, tableau, cas = textes
    assert cas == ['5 points mal desservis, tous sans eau', '1 point mal desservi, sans eau', 'Aucun point mal desservi',
                   'L\'arrêt ajoute 53 points mal desservis, tous sous 20 m.', 'L\'arrêt ajoute 1 point mal desservi, sans eau.',
                   'L\'arrêt n\'ajoute aucun point mal desservi.']
    assert total.startswith(f"{b['total']} points mal desservis, dont {b['sec']} sans eau")
    assert somme == f"{b['avant']} du cas normal + {b['nouveaux']} à cause de l'arrêt"
    assert detail == ('L\'arrêt ajoute 57 points mal desservis : 4 sans eau et 53 sous 20 m. Il aggrave aussi 144 points qui l\'étaient déjà, '
                      'dont 11 qu\'il prive d\'eau.')
    assert titre == f"{b['total']} points mal desservis sur 350, au lieu de {b['avant']}, de 6 h à 12 h"
    assert f'<td class="n">{b["avant"]}</td><td class="n">{b["total"]}</td><td class="n ecart">+{b["nouveaux"]}</td>' in tableau
    for e, n, sans, avec, h, autres in heures:
        assert h['total'] >= h['avant'] == n[1] + n[2] and h['total'] == autres[1] + autres[2] + e['sec'] + e['passe'] + e['aggrave']
        assert sum(e.values()) == 350 and n[1:] == [sans['bas'], sans['sec']]
        assert e['sec'] == avec['sec'] and all(e[c] <= touches for c in ('sec', 'passe', 'aggrave'))


@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_page_avertit_d_un_modele_qui_se_vide_seul():
    script = """
        global.window = {};
        ['moteur', 'figures', 'textes'].forEach(f => require('./static/js/hp-arret-' + f + '.js'));
        const lire = m => window.HPArretTextes.reserves({ desequilibre: [], ecartees: [], manque: m }, []);
        console.log(JSON.stringify([null, { premier: 0, lendemain: 0.005 }, { premier: 0.15, lendemain: 0.2 }, { premier: 0, lendemain: 0.2 }].map(lire)));
    """
    sortie = subprocess.run(['node', '-e', script], check=True, cwd=Path(__file__).parent.parent, timeout=30, capture_output=True).stdout
    *muets, dit = json.loads(sortie)
    assert muets == ['', '', ''] and 'manque d\'eau le lendemain : 20,0 %' in dit


@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_la_seconde_carte_ne_change_que_les_points_touches():
    """Mêmes couleurs sur les deux cartes partout où l'arrêt ne change rien ; violet ou noir ailleurs."""
    r = _comparer(SC2026, 'travaux', ['conduite:GD379', 'conduite:GD376'], 6, 6)
    script = """
        global.window = {};
        ['moteur', 'figures'].forEach(f => require('./static/js/hp-arret-' + f + '.js'));
        const F = window.HPArretFigures, r = window.HPArret.lire(JSON.parse(require('fs').readFileSync(0)), { cles: [], type: 'travaux' });
        console.log(JSON.stringify(['periode', r.a, r.a + 2].map(k => {
            const points = r.points.map((_, i) => [F.couleur(r, 0, k, i), F.couleur(r, 1, k, i), r.effet(k, i)]);
            return { points, effets: r.compterEffets(k), inchanges: r.compterInchanges(k), legende: F.legende(r, 0, k, 1).replace(/<[^>]*>/g, ' ').replace(/\\s+/g, ' ') };
        })));
    """
    sortie = subprocess.run(['node', '-e', script], check=True, cwd=Path(__file__).parent.parent, timeout=30, capture_output=True, input=json.dumps(r).encode()).stdout
    vues = json.loads(sortie)
    for vue in vues:
        for sans, avec, effet in vue['points']:
            assert avec == {'sec': 'prive', 'passe': 'touche', 'aggrave': 'touche'}.get(effet, sans) and sans in ('ok', 'bas', 'sec')
        assert sum(vue['inchanges']) + sum(vue['effets'][e] for e in ('sec', 'passe', 'aggrave')) == 350
        assert vue['inchanges'][0] == vue['effets']['']
    assert 'arrêt : 186 dont 53 bien desservis' in vues[0]['legende'] and '133 déjà mal desservis Sans eau à cause de l\'arrêt : 15' in vues[0]['legende']


@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_chaque_carte_decrit_son_propre_cas():
    """L'infobulle suit la couleur du point sur la carte survolée ; la liste nomme les heures de l'arrêt et l'eau perdue à chacune."""
    r = _comparer(SC2026, 'travaux', ['conduite:GD379', 'conduite:GD376'], 6, 6)
    script = """
        global.window = {};
        ['moteur', 'figures', 'textes'].forEach(f => require('./static/js/hp-arret-' + f + '.js'));
        const F = window.HPArretFigures, T = window.HPArretTextes, r = window.HPArret.lire(JSON.parse(require('fs').readFileSync(0)), { cles: [], type: 'travaux' });
        const vues = ['periode', r.a + 2].map(k => r.points.map((_, i) => [0, 1].map(cas => [F.couleur(r, cas, k, i), T.infobulle(r, cas, k, i)])));
        const heures = []; for (let k = r.a; k < r.f; k++) { heures.push(T.uneHeure(r, k)); }
        console.log(JSON.stringify([vues, T.duree(r), T.duree(Object.assign({}, r, { f: 24, suites: 12 })), heures]));
    """
    sortie = subprocess.run(['node', '-e', script], check=True, cwd=Path(__file__).parent.parent, timeout=30, capture_output=True, input=json.dumps(r).encode()).stdout
    vues, duree, avec_suites, heures = json.loads(sortie)
    assert duree == 'De 6 h à 12 h (tout l\'arrêt)' and avec_suites == 'De 6 h à 24 h (l\'arrêt et les 12 h suivantes)'
    mots = {'ok': 'Bien desservi (20 m ou plus)', 'bas': 'Mal desservi (sous 20 m)', 'sec': 'Sans eau', 'touche': 'Moins bien desservi à cause de l\'arrêt', 'prive': 'Sans eau à cause de l\'arrêt'}
    for vue in vues:
        for (couleur0, sans), (couleur1, avec) in vue:
            assert ', sans arrêt' in sans.split('\n')[0] and ', avec l\'arrêt' in avec.split('\n')[0] and sans != avec
            assert sans.split('\n')[1] == mots[couleur0] and avec.split('\n')[1].startswith(mots[couleur1])
            assert 'à cause' not in sans
    perdus = [float(h.split(' : ')[1].split(' ')[0].replace(',', '.')) for h in heures]
    assert len(heures) == 6 and heures[0].startswith('De 6 h à 7 h : ') and heures[0].endswith(' non fournis')
    assert sum(perdus) == pytest.approx(r['totaux']['perdu'], abs=0.6)


# ---------- Plan où l'on choisit les ouvrages ----------

@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_classes_de_diametre_de_l_adr_0029():
    """Bornes de l'étude nationale, puis tailles courantes en pouces : 2, 3, 4, 6, 8 et 12 dans six classes différentes."""
    script = """
        global.window = { HPArret: {} };
        require('./static/js/hp-arret-plan.js');
        const rang = window.HPArretPlan.classeDn;
        console.log(JSON.stringify([[50, 55, 55.1, 90, 90.1, 113, 113.1, 175, 175.1, 275, 275.1, 1200, 0, undefined].map(rang), [2, 3, 4, 6, 8, 12].map(p => rang(p * 25.4))]));
    """
    sortie = subprocess.run(['node', '-e', script], check=True, cwd=Path(__file__).parent.parent, timeout=30, capture_output=True, text=True).stdout
    assert json.loads(sortie) == [[0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, -1, -1], [0, 1, 2, 3, 4, 5]]


@pytest.mark.skipif(shutil.which('node') is None, reason='node absent')
def test_recherche_d_un_ouvrage():
    """Nom exact d'abord, puis début du nom, puis le reste ; un genre donne tous ses ouvrages ; le type d'arrêt limite les genres."""
    script = """
        global.window = {};
        ['moteur', 'choix'].forEach(f => require('./static/js/hp-arret-' + f + '.js'));
        const liste = [['conduite', 'AP1'], ['conduite', 'P10'], ['conduite', 'P1'], ['pompe', 'P1'], ['pompe', 'Relevage'], ['reservoir', 'Réserve'], ['source', 'S']].map(o => ({ genre: o[0], id: o[1] }));
        const chercher = (t, permis) => window.HPArretChoix.trouver(liste, t, permis || null).map(o => o.genre + ' ' + o.id);
        console.log(JSON.stringify([chercher('p1'), chercher('pompe'), chercher('pompe p1'), chercher('reserv'), chercher('p1', ['source', 'reservoir']), chercher(' '), chercher('zz'), chercher('réservoirs')]));
    """
    sortie = subprocess.run(['node', '-e', script], check=True, cwd=Path(__file__).parent.parent, timeout=30, capture_output=True).stdout
    assert json.loads(sortie) == [
        ['conduite P1', 'pompe P1', 'conduite P10', 'conduite AP1'], ['pompe P1', 'pompe Relevage'], ['pompe P1'], ['reservoir Réserve'], [], [], [],
        ['reservoir Réserve']]


def test_plus_de_liste_deroulante_d_ouvrages(projet):
    """Demande du propriétaire (26/12/2026) : le plan et sa recherche remplacent les listes ; sans plan, la recherche reste dans le formulaire."""
    client, cles, *_ = projet
    texte = client.get('/arret/reseau-a', headers=_entetes(cles['a'])).get_data(as_text=True)
    assert 'aoListes' not in texte and 'id="aoSansPlan"' in texte and 'id="aoVersPlan"' in texte
    js = Path(__file__).parent.parent / 'static' / 'js'
    page, plan = ((js / nom).read_text(encoding='utf-8') for nom in ('hp-arret.js', 'hp-arret-plan.js'))
    assert "$('aoSansPlan').appendChild(recherche.element)" in page and 'choixPlan.situer(o)' in page
    assert 'appendChild(o.recherche)' in plan
