"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Import d'un modèle : réservoirs [TANKS] présents dans la géométrie affichée, une seule
        ouverture EPANET pendant l'attente de l'utilisateur, plan initial déposé ensuite.
"""

import json
from pathlib import Path

import pytest

from core import processus_epanet, project_manager
from core.inp_parser import get_network_stats, normalize_coordinates, parse_inp_file

MODELE = """[TITLE]
Essai
[JUNCTIONS]
J1 10 5
[RESERVOIRS]
B1 60
[TANKS]
R1 40 2 0 4 10 0
[PIPES]
P1 B1 J1 500 200 110 0 Open
P2 J1 R1 300 150 110 0 Open
[OPTIONS]
Units CMH
Headloss H-W
[TIMES]
Duration 1:00
[COORDINATES]
B1 0 0
J1 500 0
R1 800 0
[END]
"""


@pytest.fixture
def modele(tmp_path):
    inp = tmp_path / 'essai.inp'
    inp.write_text(MODELE, encoding='utf-8')
    return inp


def test_les_reservoirs_sont_dans_la_geometrie(modele):
    noeuds, liens, coordonnees = parse_inp_file(str(modele))
    par_id = {n['id']: n for n in noeuds}
    assert {i: n['type'] for i, n in par_id.items()} == {'J1': 'junction', 'B1': 'reservoir', 'R1': 'tank'}
    assert (par_id['R1']['elevation'], par_id['R1']['x']) == (40.0, 800.0)
    assert all(lien[bout] in par_id for lien in liens for bout in ('from', 'to'))
    stats = get_network_stats(noeuds, liens)
    assert (stats['total_nodes'], stats['reservoirs'], stats['tanks'], stats['valves']) == (3, 1, 1, 0)


def test_coordonnees_lues_meme_placees_avant_les_noeuds(tmp_path):
    inp = tmp_path / 'ordre.inp'
    inp.write_text('[COORDINATES]\nJ1 7 8\n[JUNCTIONS]\nJ1 10\n', encoding='utf-8')
    noeuds, _, _ = parse_inp_file(str(inp))
    assert (noeuds[0]['x'], noeuds[0]['y']) == (7.0, 8.0)


def test_reservoir_place_sans_coordonnees(modele):
    noeuds, _, _ = parse_inp_file(str(modele))
    for n in noeuds:
        n['x'] = n['y'] = 0
    normalize_coordinates(noeuds, {})
    assert len({(n['x'], n['y']) for n in noeuds}) == 3


def test_import_une_seule_ouverture_puis_plan_initial(modele, tmp_path, monkeypatch):
    monkeypatch.setattr(project_manager, 'PROJECTS_ROOT', tmp_path / 'projects')
    ouvertures = []
    charger = project_manager.charger_reseau
    monkeypatch.setattr(project_manager, 'charger_reseau', lambda f: ouvertures.append(f) or charger(f))

    r = processus_epanet._tache_preparer_projet({'inp_source': str(modele), 'project_id': 'essai'})
    dossier = tmp_path / 'projects' / 'essai'
    assert r['avertissement_disque'] is None and r['avertissement_profils'] is None
    assert len(ouvertures) == 1
    assert r['network_profile']['counts']['tanks'] == 1
    assert r['mapping'] == json.loads((dossier / 'config' / 'mapping.json').read_text(encoding='utf-8'))
    image = dossier / 'outputs' / 'cartes' / 'schema_reseau_initial.png'
    assert not image.exists()

    assert Path(processus_epanet._tache_carte_initiale({'dossier': str(dossier)})['image']) == image
    assert image.stat().st_size > 0


def test_plan_initial_ne_recree_pas_un_projet_supprime(tmp_path):
    assert project_manager.deposer_carte_initiale(tmp_path / 'supprime') is None
    assert not (tmp_path / 'supprime').exists()
