"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Profils de demande (ADR 0031) : contrôle des valeurs, enregistrement par projet, demande de référence, et ce
        qu'EPANET calcule réellement avec un multiplicateur et une courbe.
"""

import json
import shutil
import uuid
from pathlib import Path

import pytest

from core import profils_demande as pd
from core.calage_terrain import ModeleTerrain
from core.demande_reference import demande_de_reference
from core.modele_inp import demande_du_modele, profil_du_modele
from hydropilot import create_app
from web_core.config_simulation import construire_config
from web_core.reference_normale import _defaut

INP = """[JUNCTIONS]
 A 10 5 rue ;
 B 10 1
 C 10 0
[RESERVOIRS]
 R 80
[PIPES]
 C1 R A 100 300 130 0 Open
 C2 A B 100 200 130 0 Open
 C3 B C 100 200 130 0 Open
[DEMANDS]
 C 2 rue
 C 2 nuit
[PATTERNS]
 rue 1 2 0.5 0.5
 nuit 0 0 0 4
[TIMES]
 Duration 24:00
 Hydraulic Timestep 1:00
 Pattern Timestep 1:00
[OPTIONS]
 Units LPS
 Headloss H-W
 Demand Multiplier 2
[END]
"""
SANS_DONNEES = {'profil': None, 'consommateurs': [], 'mesures': [], 'caler': False}
COURBE = [0.5] * 8 + [2.0] * 4 + [0.75] * 12


@pytest.fixture
def inp(tmp_path):
    chemin = tmp_path / 'reseau.inp'
    chemin.write_text(INP, encoding='utf-8')
    return chemin


@pytest.fixture
def projet():
    identifiant = f'_test_profils_{uuid.uuid4().hex[:8]}'
    dossier = Path('projects') / identifiant
    (dossier / 'data').mkdir(parents=True)
    (dossier / 'data' / 'reseau.inp').write_text(INP, encoding='utf-8')
    yield identifiant, dossier
    shutil.rmtree(dossier, ignore_errors=True)


@pytest.fixture
def client(connecter):
    return connecter(create_app('testing'))


def _demandes(chemin):
    """Demande totale calculée par EPANET à chaque heure, en m³/h."""
    from epyt import epanet
    reseau = epanet(str(chemin))
    try:
        r = reseau.getComputedHydraulicTimeSeries()
        rangs = [reseau.getNodeIndex(n) - 1 for n in 'ABC']
        return [sum(float(ligne[k]) for k in rangs) * 3.6 for ligne in r.Demand][:24]
    finally:
        reseau.unload()


# ---------- Demande du modèle ----------
def test_demande_du_modele_est_celle_d_epanet(inp):
    """Motifs donnés nœud par nœud, [DEMANDS] qui remplace [JUNCTIONS], nœud sans motif : même total qu'EPANET."""
    lue = demande_du_modele(inp)
    assert sorted(lue['motifs']) == ['nuit', 'rue']
    assert [lue['base_m3h'] * v for v in lue['valeurs']] == pytest.approx(_demandes(inp), abs=0.02)
    assert profil_du_modele(inp)['id'] is None and profil_du_modele(inp)['motifs'] == 2


def test_motif_donne_noeud_par_noeud(tmp_path):
    """SC2026-Base : aucun motif par défaut, le même motif à chaque nœud ; la courbe affichée était plate."""
    inp = tmp_path / 'm.inp'
    inp.write_text('[JUNCTIONS]\n A 1 5 13\n B 1 7 13\n[PATTERNS]\n 13 0.5 1.5\n[OPTIONS]\n Units CMH\n[END]\n', encoding='utf-8')
    assert profil_du_modele(inp) == {'id': '13', 'motifs': 1, 'valeurs': [0.5, 1.5] * 12}
    assert demande_du_modele(inp)['base_m3h'] == pytest.approx(12)


@pytest.mark.parametrize('multiplicateur, courbe', [(1.5, None), (1.0, COURBE), (0.5, COURBE)])
def test_epanet_calcule_la_demande_annoncee(inp, multiplicateur, courbe):
    lue = demande_du_modele(inp)
    with ModeleTerrain(inp, dict(SANS_DONNEES), multiplicateur, courbe=courbe) as calcul:
        obtenue = _demandes(calcul.chemin)
    assert obtenue == pytest.approx([lue['base_m3h'] * v * multiplicateur for v in courbe or lue['valeurs']], abs=0.02)


def test_gros_consommateur_mesure_jamais_multiplie(projet):
    identifiant, dossier = projet
    inp = dossier / 'data' / 'reseau.inp'
    terrain = dossier / 'data' / 'mesures_terrain'
    from core.donnees_terrain import dossier_terrain, enregistrer, types_elements, valider
    enregistrer(dossier, valider({'consommateurs': [{'noeud': 'A', 'debit_ls': 3, 'repartition': 'constante'}]}, types_elements(inp)))
    assert dossier_terrain(dossier).exists() or terrain.exists()
    r = demande_de_reference(dossier, inp)
    assert r['fixe_m3h'] == pytest.approx([3 * 3.6] * 24)
    from core.donnees_terrain import lire
    with ModeleTerrain(inp, lire(dossier, types_elements(inp)), 2.0) as calcul:
        obtenue = _demandes(calcul.chemin)
    assert obtenue == pytest.approx([r['base_m3h'] * v * 2 + f for v, f in zip(r['courbe'], r['fixe_m3h'], strict=True)], abs=0.02)


# ---------- Valeurs reçues ----------
@pytest.mark.parametrize('corps', [
    {'multiplicateur': 0}, {'multiplicateur': -1}, {'multiplicateur': 10.1}, {'multiplicateur': float('nan')}, {'multiplicateur': '2'},
    {'multiplicateur': True}, {'courbe': [1] * 23}, {'courbe': [1] * 23 + [-1]}, {'courbe': [1] * 23 + [20.5]}, {'courbe': [0] * 24},
    {'courbe': [1] * 23 + ['1']}, {'courbe': 'x'}, 'texte', [1],
])
def test_valeurs_impossibles_refusees(corps):
    with pytest.raises(pd.DemandeInvalide):
        pd.lire_demande(corps)


def test_demande_du_modele_reste_le_cas_normal():
    for corps in (None, {}, {'nom': 'X', 'multiplicateur': 1, 'courbe': None}):
        assert pd.lire_demande(corps) is None
        assert construire_config({'demande': corps})['scenario'] == 'normal'
    config = construire_config({'demande': {'nom': 'Semaine du marché', 'multiplicateur': 1.5, 'courbe': None}})
    assert config['scenario'] == 'PROFIL' and config['demande'] == {'nom': 'Semaine du marché', 'multiplicateur': 1.5, 'courbe': None}


@pytest.mark.parametrize('nom', ['../x', 'a\\b', 'C:x', 'a\x00b', 'x' * 61, '   '])
def test_noms_dangereux_ou_vides_refuses(tmp_path, nom):
    with pytest.raises(pd.DemandeInvalide):
        pd.creer(tmp_path, {'nom': nom, 'multiplicateur': 2})


@pytest.mark.parametrize('scenario, profil, attendu', [
    ('NORMAL', 'MODELE', None), ('POINTE', 'MODELE', ('Pointe', 1.5)), ('ETE', 'DOMESTIQUE', ('Été, Domestique', 1.4)), ('normal', 'INDUSTRIEL', ('Industriel', 1)),
])
def test_anciens_reglages_donnent_la_meme_demande(scenario, profil, attendu):
    d = pd.demande_ancienne({'scenario': scenario, 'demand_profile': profil})
    assert (d and (d['nom'], d['multiplicateur'])) == attendu
    if d:
        assert pd.lire_demande(d) == d and (d['courbe'] is None) == (profil == 'MODELE')


# ---------- Enregistrement ----------
def test_creer_modifier_supprimer(tmp_path):
    a = pd.creer(tmp_path, {'nom': '  Semaine   du marché ', 'multiplicateur': 1.2, 'courbe': COURBE})
    assert a == {'id': 'P1', 'nom': 'Semaine du marché', 'multiplicateur': 1.2, 'courbe': COURBE}
    for nom in ('semaine DU marché', 'Celui du modèle', 'normal'):
        with pytest.raises(pd.DemandeInvalide):
            pd.creer(tmp_path, {'nom': nom, 'multiplicateur': 2})
    pd.modifier(tmp_path, 'P1', {'nom': 'SEMAINE du marché'})   # seule la casse change : ce n'est pas un doublon
    pd.modifier(tmp_path, 'P1', {'multiplicateur': 2, 'courbe': None})
    assert pd.lister(tmp_path) == [{'id': 'P1', 'nom': 'SEMAINE du marché', 'multiplicateur': 2, 'courbe': None}]
    pd.supprimer(tmp_path, 'P1')
    assert pd.lister(tmp_path) == []
    assert pd.creer(tmp_path, {'nom': 'Autre', 'multiplicateur': 2})['id'] == 'P2'   # un identifiant ne resert jamais
    with pytest.raises(pd.ProfilAbsent):
        pd.modifier(tmp_path, 'P1', {'nom': 'Z'})


def test_fichier_abime_jamais_ecrase(tmp_path):
    (tmp_path / pd.FICHIER).write_text('{"profils": [', encoding='utf-8')
    with pytest.raises(pd.DemandeInvalide):
        pd.creer(tmp_path, {'nom': 'A', 'multiplicateur': 2})
    assert (tmp_path / pd.FICHIER).read_text(encoding='utf-8') == '{"profils": ['


def test_choix_des_profils_a_comparer(tmp_path):
    for n in range(4):
        pd.creer(tmp_path, {'nom': f'N{n}', 'multiplicateur': n + 2})
    lus = pd.profils_a_comparer(tmp_path, ['NORMAL', 'P2', 'P2'])
    assert [(p['code'], p['nom']) for p in lus] == [('NORMAL', 'Celui du modèle'), ('P2', 'N1')]
    assert lus[0]['demande'] is None and lus[1]['demande']['multiplicateur'] == 3
    for codes in (None, [], ['NORMAL'], ['NORMAL', 'NORMAL'], ['NORMAL', 'P1', 'P2', 'P3', 'P4'], ['NORMAL', 'P9'], ['P1', '../x']):
        with pytest.raises(pd.DemandeInvalide):
            pd.profils_a_comparer(tmp_path, codes)


# ---------- Routes ----------
def test_parcours_par_les_routes(client, projet):
    identifiant, dossier = projet
    url = f'/profils_demande/{identifiant}'
    lu = client.get(f'/get_simulation_profiles?project_id={identifiant}').get_json()
    assert lu['profils'] == [] and lu['demande']['motifs'] == 2 and lu['demande']['nom'] == 'Celui du modèle'
    cree = client.post(url, json={'nom': 'Été', 'multiplicateur': 1.4, 'courbe': None})
    assert cree.status_code == 200 and cree.get_json()['profil']['id'] == 'P1'
    assert client.post(url, json={'nom': 'été', 'multiplicateur': 1.4}).status_code == 400
    assert client.put(f'{url}/P1', json={'nom': 'Juillet'}).get_json()['profils'][0]['nom'] == 'Juillet'
    assert client.get(f'/get_simulation_profiles?project_id={identifiant}').get_json()['profils'][0]['multiplicateur'] == 1.4
    assert client.put(f'{url}/P9', json={'nom': 'Z'}).status_code == 404
    assert client.post(url, data='x', content_type='application/json').status_code == 400
    assert client.delete(f'{url}/P1').get_json()['profils'] == []
    assert json.loads((dossier / pd.FICHIER).read_text(encoding='utf-8')) == {'suivant': 2, 'profils': []}


def test_lecteur_ne_modifie_pas_les_profils(connecter, projet):
    identifiant, dossier = projet
    lecteur = connecter(create_app('testing'), role='viewer')
    assert lecteur.get(f'/get_simulation_profiles?project_id={identifiant}').status_code == 200
    assert lecteur.post(f'/profils_demande/{identifiant}', json={'nom': 'A', 'multiplicateur': 2}).status_code in (403, 404)
    assert not (dossier / pd.FICHIER).exists()


def test_reglages_enregistres_avant_les_profils(client, projet):
    """Un ancien réglage « Pointe » se recharge avec la même demande ; un nouveau garde la sienne."""
    identifiant, _ = projet
    assert client.post(f'/save_scenario/{identifiant}', json={'name': 'ancien', 'scenario': 'POINTE', 'demand_profile': 'MODELE'}).get_json()['success']
    voulue = {'nom': 'Marché', 'multiplicateur': 2, 'courbe': COURBE}
    assert client.post(f'/save_scenario/{identifiant}', json={'name': 'nouveau', 'demande': voulue}).get_json()['success']
    assert client.post(f'/save_scenario/{identifiant}', json={'name': 'faux', 'demande': {'multiplicateur': 99}}).status_code == 400
    lus = {r['name']: r['config'] for r in client.get(f'/list_scenarios/{identifiant}').get_json()}
    assert lus['ancien']['demande'] == {'nom': 'Pointe', 'multiplicateur': 1.5, 'courbe': None}
    assert lus['nouveau']['demande'] == voulue and 'faux' not in lus


def test_calcul_refuse_avec_une_demande_impossible(client, projet, monkeypatch):
    identifiant, _ = projet
    import web_core.web_routes_workflow as routes
    monkeypatch.setattr(routes, 'lancer_en_arriere_plan', lambda *a, **k: pytest.fail('aucun calcul ne doit partir'))
    refus = client.post('/run_simulation', json={'project_id': identifiant, 'config': {'demande': {'multiplicateur': 0}}})
    assert refus.status_code == 400 and 'multiplicateur' in refus.get_json()['error']
    refus = client.post('/run_auto_workflow', json={'project_id': identifiant, 'config': {'comparer': ['NORMAL']}})
    assert refus.status_code == 400 and 'de 2 à 4 profils' in refus.get_json()['error']


# ---------- Page « Arrêt d'ouvrage » ----------
def test_calcul_avec_un_profil_n_est_pas_le_cas_normal(tmp_path):
    resultats = {'project_info': {'scenario': 'PROFIL'}, 'simulation_metadata': {'pattern': {'id': 'MODELE'}}}
    assert _defaut('essai', resultats, None, tmp_path) == 'La dernière simulation porte sur une autre demande que celle du modèle.'
