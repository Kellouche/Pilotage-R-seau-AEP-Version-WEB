"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Arrêt d'une simulation par la route /stop_simulation, puis lecture de l'état annulé.
"""

import json
import shutil
import uuid
from pathlib import Path

import pytest

from app import create_app


@pytest.fixture
def projet():
    dossier = Path('projects') / f'_test_arret_{uuid.uuid4().hex[:8]}'
    dossier.mkdir(parents=True)
    yield dossier
    shutil.rmtree(dossier, ignore_errors=True)


def test_stop_simulation_endpoint(connecter, projet):
    client = connecter(create_app('testing'))
    (projet / 'simulation_status.json').write_text(json.dumps({
        'job_id': 'test-job-123', 'status': 'running', 'progress': 45, 'message': 'Calcul en cours...',
    }), encoding='utf-8')

    reponse = client.post(f'/stop_simulation/{projet.name}', json={'reason': 'Arrêt demandé par test'})
    assert reponse.status_code == 200
    assert reponse.get_json()['success'] is True
    assert reponse.get_json()['status'] == 'cancelled'

    etat = client.get(f'/simulation_status/{projet.name}').get_json()
    assert etat['status'] == 'cancelled'
    assert 'Arrêt demandé par test' in etat['message']
