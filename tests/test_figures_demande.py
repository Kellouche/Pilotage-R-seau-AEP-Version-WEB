"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Figures à la demande (E1c) : tracées dans un processus à part, sur le modèle calculé,
        sans sortir du dossier du projet.
"""

import json
import shutil
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from PIL import Image

import web_core.web_routes_export as routes
from app import app
from core.processus_epanet import ProcessusInterrompu, ServeurOccupe

INP = """[JUNCTIONS]
 J1 100 5
 J2 95 3
[RESERVOIRS]
 R1 150
[PIPES]
 P1 R1 J1 1000 200 100 0 Open
 P2 J1 J2 500 150 100 0 Open
[TIMES]
 Duration 3:00
[OPTIONS]
 Units LPS
 Headloss H-W
[COORDINATES]
 R1 0 0
 J1 100 0
 J2 200 50
[END]
"""
RESULTATS = {
    'project_info': {'name': 'essai'},
    'summary': {},
    'params_used': {'seuil': 20, 'seuil_max': 70, 'seuil_vitesse_min': 0.3, 'seuil_vitesse_max': 2},
    'simulation': {
        'time_hours': [0, 1, 2, 3],
        'node_pressure_ts': {'J1': [45, 44, 43, 45], 'J2': [48, 18, 45, 48]},
        'link_velocity_ts': {'P1': [0.4, 0.5, 0.6, 0.4], 'P2': [0.2, 0.25, 0.3, 0.2]},
        'node_pressure_stats': {'J1': {'min': 43, 'max': 45, 'avg': 44.25}, 'J2': {'min': 18, 'max': 48, 'avg': 39.75}},
        'source_node_ids': ['R1'],
    },
}


@pytest.fixture
def client(connecter):
    return connecter(app)


def _creer(racine=Path('projects')):
    dossier = racine / f'_test_figures_{uuid.uuid4().hex[:8]}'
    (dossier / 'data').mkdir(parents=True)
    (dossier / 'data' / 'reseau.inp').write_text(INP, encoding='utf-8')
    (dossier / 'results_core.json').write_text(json.dumps(RESULTATS), encoding='utf-8')
    (dossier / 'outputs' / 'courbes').mkdir(parents=True)
    Image.new('RGB', (40, 30), 'white').save(dossier / 'outputs' / 'courbes' / 'pressure_time_series.png')
    return dossier


@pytest.fixture
def projet():
    dossier = _creer()
    yield dossier
    shutil.rmtree(dossier, ignore_errors=True)


def test_lot_complet_deux_projets_en_meme_temps(client, projet):
    """Les cartes ont besoin d'EPANET : deux demandes simultanées ne doivent ni planter ni se mélanger."""
    autre = _creer()
    session = client.get_cookie(app.config['SESSION_COOKIE_NAME']).value
    try:
        ancienne = projet / 'outputs' / 'graphiques_300_dpi' / 'pressure_time_series_publication.png'
        ancienne.parent.mkdir()
        ancienne.write_bytes(b'figure du client')

        def demander(dossier):
            fil = app.test_client()
            fil.set_cookie(app.config['SESSION_COOKIE_NAME'], session)
            return fil.post(f'/generate_all_high_res/{dossier.name}')

        with ThreadPoolExecutor(2) as groupe:
            reponses = list(groupe.map(demander, (projet, autre)))
        for dossier, reponse in zip((projet, autre), reponses):
            corps = reponse.get_json()
            assert reponse.status_code == 200, corps
            noms = {f.name for f in (dossier / 'outputs' / 'graphiques_300_dpi').glob('*.png')}
            assert {'pressions_enveloppe.png', 'carte_heures_sous_seuil.png', 'vitesses_carte_classes.png'} <= noms
            assert corps['files_count'] >= 5
            assert not list((dossier / 'outputs').rglob('*.tmp'))
        assert ancienne.read_bytes() == b'figure du client'
    finally:
        shutil.rmtree(autre, ignore_errors=True)


def test_figure_retracee_avec_le_style(client, projet):
    reponse = client.post(f'/generate_high_res/{projet.name}', json={
        'file_path': 'courbes/pressure_time_series.png', 'style': 'publication', 'style_overrides': {'image_quality': {'dpi': 100}}})
    corps = reponse.get_json()
    assert reponse.status_code == 200, corps
    with Image.open(projet / 'outputs' / 'graphiques_300_dpi' / 'pressure_time_series_publication.png') as image:
        assert image.size[0] > 400  # l'image d'origine fait 40 px : la figure a bien été retracée


def test_aucun_fichier_hors_du_projet(client, projet):
    autre = _creer()
    try:
        for chemin in (f'../../{autre.name}/outputs/courbes/pressure_time_series.png', str((autre / 'data').resolve()),
                       '..\\..\\x.png', 'courbes'):
            reponse = client.post(f'/generate_high_res/{projet.name}', json={'file_path': chemin})
            assert reponse.status_code == 404, chemin
        assert not (projet / 'outputs' / 'graphiques_300_dpi').exists()
    finally:
        shutil.rmtree(autre, ignore_errors=True)


@pytest.mark.parametrize('dpi', [0, 100000, 'grand', None])
def test_resolution_bornee(client, projet, dpi):
    reponse = client.post(f'/generate_high_res/{projet.name}', json={
        'file_path': 'courbes/pressure_time_series.png', 'style_overrides': {'image_quality': {'dpi': dpi}}})
    assert reponse.status_code == 400


@pytest.mark.parametrize('taille', [0, 400, 'grand', None])
def test_taille_de_texte_bornee(client, projet, taille):
    reponse = client.post(f'/generate_high_res/{projet.name}', json={
        'file_path': 'courbes/pressure_time_series.png', 'style_overrides': {'fonts': {'title_size': taille}}})
    assert reponse.status_code == 400 and 'points' in reponse.get_json()['error']


@pytest.mark.parametrize('panne, code', [(ServeurOccupe('Réessayez dans une minute.'), 503), (ProcessusInterrompu('code 139'), 500)])
def test_echec_lisible(client, projet, monkeypatch, panne, code):
    def echouer(*_a, **_k):
        raise panne
    monkeypatch.setattr(routes, 'executer', echouer)
    for reponse in (client.post(f'/generate_all_high_res/{projet.name}'), client.get(f'/generate_pressure_loss_profiles/{projet.name}')):
        assert reponse.status_code == code
        assert '139' not in reponse.get_json()['error']


def test_refuse_pendant_un_calcul(client, projet, monkeypatch):
    monkeypatch.setattr(routes, 'simulation_en_cours', lambda _p: True)
    assert client.post(f'/generate_all_high_res/{projet.name}').status_code == 409


def test_profils_de_perte_de_charge(client, projet):
    dossier = projet / 'outputs' / 'courbes' / 'pression_vitesse'
    dossier.mkdir()
    reponse = client.get(f'/generate_pressure_loss_profiles/{projet.name}')
    assert reponse.status_code == 200 and reponse.get_json()['count'] == 0
    assert client.get('/generate_pressure_loss_profiles/_inexistant_999').status_code == 404


def test_aucune_route_ne_trace_dans_le_serveur():
    """Ni epyt ni pyplot dans les modules de routes d'export et de sorties."""
    for nom in ('web_routes_export', 'web_routes_outputs', 'web_routes_galerie', 'web_routes_report'):
        source = Path(sys.modules[f'web_core.{nom}'].__file__).read_text(encoding='utf-8')
        assert 'pyplot' not in source and 'charger_reseau' not in source and 'matplotlib' not in source, nom
