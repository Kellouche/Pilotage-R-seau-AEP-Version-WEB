"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-21
Date de modification : 2026-12-22
Objet : Règle imposée des mesures journalières (/save_daily_inputs) : un seul point par série,
        3 mesures de pression et 3 mesures de débit entrant, à 3 heures distinctes. Les séries
        incomplètes, mélangeant plusieurs points ou répétant une heure sont refusées (400) ;
        une série conforme est écrite dans les CSV du projet de test, puis nettoyée.
"""

import json
import shutil
import uuid
from pathlib import Path

import pytest

from app import app
from web_core.web_simulation_pipeline import inp_avec_facteur_demande, inp_avec_pattern_horaire, lire_pattern_horaire


@pytest.fixture
def client():
    ancien = app.config.get('AUTH_REQUIRED', True)
    app.config['AUTH_REQUIRED'] = False  # transitoire : retiré en tâche S3
    app.config['TESTING'] = True
    try:
        with app.test_client() as c:
            yield c
    finally:
        app.config['AUTH_REQUIRED'] = ancien


@pytest.fixture
def projet_mesures():
    identifiant = f'_test_mesures_{uuid.uuid4().hex[:8]}'
    dossier = Path('projects') / identifiant
    yield identifiant, dossier
    shutil.rmtree(dossier, ignore_errors=True)


def _serie(point, valeurs, cle, heures=('00:00', '06:00', '18:00')):
    return [
        {'date_heure': f'2026-12-21T{h}', 'point_id': point, cle: str(v)}
        for h, v in zip(heures, valeurs)
    ]


def _corps(pression, debit, demand=None):
    return {
        'pressure_rows': pression,
        'inlet_rows': debit,
        'hourly_demand_pattern': demand or [],
    }


def _poster(client, identifiant, corps):
    return client.post(f'/save_daily_inputs/{identifiant}', data=json.dumps(corps), content_type='application/json')


def test_refuse_moins_de_trois_pressions(client, projet_mesures):
    identifiant, _ = projet_mesures
    pression = _serie('BD1', [20, 21], 'pression_bar', heures=('00:00', '06:00'))
    debit = _serie('R1', [10, 11, 12], 'debit_ls')
    reponse = _poster(client, identifiant, _corps(pression, debit))
    assert reponse.status_code == 400
    assert '3 mesures de pression' in reponse.get_json()['error']


def test_refuse_heures_identiques(client, projet_mesures):
    identifiant, _ = projet_mesures
    pression = _serie('BD1', [20, 21, 22], 'pression_bar', heures=('06:00', '06:00', '18:00'))
    debit = _serie('R1', [10, 11, 12], 'debit_ls')
    reponse = _poster(client, identifiant, _corps(pression, debit))
    assert reponse.status_code == 400
    assert 'heures distinctes' in reponse.get_json()['error']


def test_refuse_valeur_manquante(client, projet_mesures):
    identifiant, _ = projet_mesures
    pression = _serie('BD1', [20, '', 22], 'pression_bar')
    debit = _serie('R1', [10, 11, 12], 'debit_ls')
    reponse = _poster(client, identifiant, _corps(pression, debit))
    assert reponse.status_code == 400
    assert 'valeur manquante' in reponse.get_json()['error']


def test_accepte_et_ecrit_trois_plus_trois(client, projet_mesures):
    identifiant, dossier = projet_mesures
    pression = _serie('BD1', [20, 21, 22], 'pression_bar')
    debit = _serie('BD1', [10, 11, 12], 'debit_ls')
    reponse = _poster(client, identifiant, _corps(pression, debit, demand=[1.0] * 24))
    assert reponse.status_code == 200 and reponse.get_json()['success'] is True

    lignes_p = (dossier / 'inputs' / 'daily' / 'pressure_timeseries.csv').read_text(encoding='utf-8').strip().splitlines()
    lignes_q = (dossier / 'inputs' / 'daily' / 'inlet_flow_timeseries.csv').read_text(encoding='utf-8').strip().splitlines()
    lignes_d = (dossier / 'inputs' / 'daily' / 'hourly_demand_pattern.csv').read_text(encoding='utf-8').strip().splitlines()
    assert len(lignes_p) == 4 and all('BD1' in ligne for ligne in lignes_p[1:])
    assert len(lignes_q) == 4 and all('BD1' in ligne for ligne in lignes_q[1:])
    assert len(lignes_d) == 25
    # Le débit est converti en m³/h : 10 l/s = 36 m³/h.
    assert lignes_q[1].split(';')[2] == '36.00'


def test_refuse_profil_horaire_incomplet(client, projet_mesures):
    identifiant, _ = projet_mesures
    pression = _serie('BD1', [20, 21, 22], 'pression_bar')
    debit = _serie('BD1', [10, 11, 12], 'debit_ls')
    reponse = _poster(client, identifiant, _corps(pression, debit, demand=[1.0] * 23))
    assert reponse.status_code == 400
    assert '24 valeurs' in reponse.get_json()['error']


def test_refuse_profil_horaire_negatif(client, projet_mesures):
    identifiant, _ = projet_mesures
    pression = _serie('BD1', [20, 21, 22], 'pression_bar')
    debit = _serie('BD1', [10, 11, 12], 'debit_ls')
    reponse = _poster(client, identifiant, _corps(pression, debit, demand=[1.0] * 23 + [-0.5]))
    assert reponse.status_code == 400
    assert 'positives' in reponse.get_json()['error']


def test_refuse_points_differents_entre_pression_et_debit(client, projet_mesures):
    identifiant, _ = projet_mesures
    pression = _serie('BD1', [20, 21, 22], 'pression_bar')
    debit = _serie('R1', [10, 11, 12], 'debit_ls')
    reponse = _poster(client, identifiant, _corps(pression, debit))
    assert reponse.status_code == 400
    assert 'mêmes points' in reponse.get_json()['error']


def test_refuse_heures_differentes_entre_pression_et_debit(client, projet_mesures):
    identifiant, _ = projet_mesures
    pression = _serie('BD1', [20, 21, 22], 'pression_bar')
    debit = _serie('BD1', [10, 11, 12], 'debit_ls', heures=('01:00', '07:00', '19:00'))
    reponse = _poster(client, identifiant, _corps(pression, debit))
    assert reponse.status_code == 400
    assert 'mêmes heures' in reponse.get_json()['error']


def test_accepte_deux_points_de_trois_mesures(client, projet_mesures):
    identifiant, dossier = projet_mesures
    pression = _serie('BD1', [20, 21, 22], 'pression_bar') + _serie('BD2', [12, 13, 14], 'pression_bar')
    debit = _serie('BD1', [10, 11, 12], 'debit_ls') + _serie('BD2', [6, 7, 8], 'debit_ls')
    reponse = _poster(client, identifiant, _corps(pression, debit))
    assert reponse.status_code == 200 and reponse.get_json()['success'] is True
    lignes_p = (dossier / 'inputs' / 'daily' / 'pressure_timeseries.csv').read_text(encoding='utf-8').strip().splitlines()
    lignes_q = (dossier / 'inputs' / 'daily' / 'inlet_flow_timeseries.csv').read_text(encoding='utf-8').strip().splitlines()
    assert len(lignes_p) == 7 and len(lignes_q) == 7
    assert sum(1 for ligne in lignes_p[1:] if ligne.split(';')[1] == 'BD1') == 3
    assert sum(1 for ligne in lignes_p[1:] if ligne.split(';')[1] == 'BD2') == 3


def test_lire_pattern_horaire(tmp_path):
    projet = tmp_path / 'projet'
    dossier = projet / 'inputs' / 'daily'
    dossier.mkdir(parents=True)
    fichier = dossier / 'hourly_demand_pattern.csv'
    fichier.write_text('hour;multiplier;source;qualite\n00;1.0;x;y\n', encoding='utf-8')
    assert lire_pattern_horaire(projet) == []

    lignes = ['hour;multiplier;source;qualite'] + [f'{h:02d};1.000;x;y' for h in range(24)]
    fichier.write_text('\n'.join(lignes), encoding='utf-8')
    assert len(lire_pattern_horaire(projet)) == 24


def test_inp_avec_pattern_horaire(tmp_path):
    inp = tmp_path / 'mini.inp'
    inp.write_text("""[JUNCTIONS]
 J1 100 5 ANCIEN
 J2 90 3
[DEMANDS]
 J1 5 ANCIEN
[PATTERNS]
 ANCIEN 1 2 3
 HP_HORAIRE 9 9
[OPTIONS]
 Units LPS
 Pattern ANCIEN
[END]
""", encoding='utf-8')
    valeurs = [round(0.5 + i / 24, 3) for i in range(24)]

    chemin = inp_avec_pattern_horaire(inp, valeurs)
    try:
        texte = Path(chemin).read_text(encoding='utf-8')
        assert 'J1 100 5 HP_HORAIRE' in texte
        assert 'J2 90 3 HP_HORAIRE' in texte
        assert 'J1 5 HP_HORAIRE' in texte
        assert ' Pattern HP_HORAIRE' in texte and ' Pattern ANCIEN' not in texte
        assert 'ANCIEN 1 2 3' in texte
        ecrites = [float(x) for ligne in texte.splitlines() if ligne.startswith('HP_HORAIRE') for x in ligne.split()[1:]]
        assert len(ecrites) == 24
    finally:
        Path(chemin).unlink()


def test_inp_avec_facteur_demande(tmp_path):
    inp = tmp_path / 'mini.inp'
    inp.write_text('[JUNCTIONS]\n J1 100 4\n J2 90 0\n[DEMANDS]\n J1 2\n[END]\n', encoding='utf-8')
    chemin = inp_avec_facteur_demande(inp, 1.5)
    try:
        texte = Path(chemin).read_text(encoding='utf-8')
        assert 'J1 100 6' in texte
        assert 'J1 3' in texte
        assert 'J2 90 0' in texte
    finally:
        Path(chemin).unlink()


def test_facteur_de_demande_transmis_au_calcul(tmp_path, monkeypatch):
    from web_core import web_simulation_pipeline as w

    inp = tmp_path / 'mini.inp'
    inp.write_text('[JUNCTIONS]\n J1 100 4\n[END]\n', encoding='utf-8')
    vus = {}

    def faux_execute(args, progress_cb=None):
        vus['inp'] = args.inp
        vus['texte'] = Path(args.inp).read_text(encoding='utf-8')
        raise RuntimeError('arrêt du test')

    monkeypatch.setattr(w, 'execute_simulation', faux_execute)
    pipeline = w.WebSimulationPipeline('_test_projet', str(inp))
    pipeline.project_path = tmp_path
    with pytest.raises(RuntimeError):
        pipeline.run_web_simulation(config_overrides={'demand_factor': 1.5})
    assert vus['inp'] != str(inp)
    assert 'J1 100 6' in vus['texte']
