"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Réponses JSON volumineuses : compressées si le navigateur l'accepte, identiques une fois lues, et allégées du
        détail des heures critiques que les pages ne lisent pas.
"""

import gzip
import json
from pathlib import Path

import pytest
from flask import Flask, jsonify, make_response

from hydropilot.compression import TAILLE_MINIMALE, compresser_json
from web_core.web_routes_projects import _alleger

DONNEES = {'valeurs': list(range(TAILLE_MINIMALE))}


@pytest.fixture
def client():
    app = Flask(__name__)
    app.after_request(compresser_json)
    app.add_url_rule('/gros', 'gros', lambda: jsonify(DONNEES))
    app.add_url_rule('/petit', 'petit', lambda: jsonify({'a': 1}))
    app.add_url_rule('/erreur', 'erreur', lambda: (jsonify(DONNEES), 500))
    app.add_url_rule('/page', 'page', lambda: make_response('<p>x</p>' * TAILLE_MINIMALE))
    return app.test_client()


def test_gros_json_compresse_et_identique(client):
    r = client.get('/gros', headers={'Accept-Encoding': 'gzip, br'})
    assert r.headers['Content-Encoding'] == 'gzip' and 'Accept-Encoding' in r.headers['Vary']
    assert int(r.headers['Content-Length']) == len(r.data)
    assert json.loads(gzip.decompress(r.data)) == DONNEES


@pytest.mark.parametrize('adresse, accepte', [('/gros', ''), ('/gros', 'gzip;q=0'), ('/petit', 'gzip'), ('/erreur', 'gzip'), ('/page', 'gzip')])
def test_reponse_laissee_telle_quelle(client, adresse, accepte):
    assert 'Content-Encoding' not in client.get(adresse, headers={'Accept-Encoding': accepte}).headers


def test_detail_des_heures_critiques_non_envoye():
    r = {'summary': {'a': 1}, 'desktop_result': {'crossing_analysis': {
        'critical_hours': [1], 'node_ranking': [2], 'temporal_spatial_crossing': {'critical_hours': 3, 'critical_hours_data': [4]}}}}
    assert _alleger(r) == {'summary': {'a': 1}, 'desktop_result': {'crossing_analysis': {
        'node_ranking': [2], 'temporal_spatial_crossing': {'critical_hours': 3}}}}
    assert _alleger({'desktop_result': None}) == {'desktop_result': None}


def test_aucune_page_ne_lit_ce_detail():
    lus = [f.name for f in Path('static/js').rglob('*.js') if 'critical_hours' in f.read_text(encoding='utf-8')]
    assert lus == []


def test_resultats_lus_une_seule_fois_par_la_page():
    """Le premier téléchargement est transmis à l'affichage, qui ne recommence pas."""
    figures = Path('static/js/hp-simulation-3-figures.js').read_text(encoding='utf-8')
    suivi = Path('static/js/hp-simulation-1-suivi.js').read_text(encoding='utf-8')
    assert '{ resultats: results }' in figures and 'options.resultats ? null : await fetch(' in suivi


def test_chemins_critiques_envoyes_une_seule_fois():
    chemins = {'N1': {'segments': [1]}}
    r = _alleger({'desktop_result': {'critical_paths_analysis': chemins}, 'simulation': {'critical_paths_analysis': dict(chemins), 'x': 1},
                  'decision_intelligence': {'critical_paths_analysis': dict(chemins), 'y': 2}})
    assert r == {'desktop_result': {'critical_paths_analysis': chemins}, 'simulation': {'x': 1}, 'decision_intelligence': {'y': 2}}
    # Une version différente, ou la seule disponible, reste envoyée.
    seul = {'simulation': {'critical_paths_analysis': chemins}}
    assert _alleger({**seul, 'desktop_result': {}}) == {**seul, 'desktop_result': {}}
    autre = {'desktop_result': {'critical_paths_analysis': {'N2': {}}}, **seul}
    assert _alleger(json.loads(json.dumps(autre))) == autre
