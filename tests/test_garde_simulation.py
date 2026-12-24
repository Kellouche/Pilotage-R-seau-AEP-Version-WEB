"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-17
Date de modification : 2026-12-24
Objet : Garde contre le double lancement d'une simulation (web_core/garde_simulation.py) et
        réponse 409 des routes /run_simulation, /run_auto_workflow et /run_auto_workflow_continue. Aucun calcul n'est lancé :
        les projets de test n'ont pas de modèle .inp.
"""
import json
import os
import shutil
import sys
import time
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app  # noqa: E402
from core.identite_processus import identite_courante  # noqa: E402
from web_core.garde_simulation import DELAI_INACTIVITE_S, simulation_en_cours  # noqa: E402


def test_un_calcul_vivant_se_signale_bien_avant_le_delai():
    from core import processus_epanet
    assert processus_epanet.RAPPEL_SUIVI_S * 5 <= DELAI_INACTIVITE_S


def _ecrire_etat(dossier, statut, age_s=0):
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / 'simulation_status.json'
    fichier.write_text(json.dumps({'status': statut, 'progress': 40}), encoding='utf-8')
    if age_s:
        instant = time.time() - age_s
        os.utime(fichier, (instant, instant))
    return fichier


class TestSimulationEnCours:
    def test_sans_fichier_etat(self, tmp_path):
        assert simulation_en_cours(tmp_path) is False

    def test_calcul_recent_en_cours(self, tmp_path):
        _ecrire_etat(tmp_path, 'running')
        assert simulation_en_cours(tmp_path) is True

    @pytest.mark.parametrize('statut', ['completed', 'cancelled', 'error', 'not_started'])
    def test_autres_etats_ne_bloquent_pas(self, tmp_path, statut):
        _ecrire_etat(tmp_path, statut)
        assert simulation_en_cours(tmp_path) is False

    def test_calcul_abandonne_ne_bloque_plus(self, tmp_path):
        _ecrire_etat(tmp_path, 'running', age_s=DELAI_INACTIVITE_S + 60)
        assert simulation_en_cours(tmp_path) is False

    def test_fichier_illisible_ne_bloque_pas(self, tmp_path):
        (tmp_path / 'simulation_status.json').write_text('{pas du json', encoding='utf-8')
        assert simulation_en_cours(tmp_path) is False


@pytest.fixture
def projet_garde():
    identifiant = f'_test_garde_{uuid.uuid4().hex[:8]}'
    dossier = Path('projects') / identifiant
    yield identifiant, dossier
    shutil.rmtree(dossier, ignore_errors=True)


@pytest.fixture
def client(connecter):
    return connecter(app)


class TestRoutesRefusentDoubleLancement:
    @pytest.mark.parametrize('route', ['/run_simulation', '/run_auto_workflow', '/run_auto_workflow_continue'])
    def test_refus_409_si_calcul_en_cours(self, client, projet_garde, route):
        identifiant, dossier = projet_garde
        _ecrire_etat(dossier, 'running')
        reponse = client.post(route, json={'project_id': identifiant})
        assert reponse.status_code == 409
        corps = reponse.get_json()
        assert corps['deja_en_cours'] is True
        assert 'déjà en cours' in corps['error']

    def test_calcul_abandonne_laisse_passer(self, client, projet_garde):
        identifiant, dossier = projet_garde
        _ecrire_etat(dossier, 'running', age_s=DELAI_INACTIVITE_S + 60)
        reponse = client.post('/run_auto_workflow', json={'project_id': identifiant})
        # La garde est levée : la route va plus loin et refuse faute de modèle .inp
        assert reponse.status_code == 400
        assert '.inp' in reponse.get_json()['error']


class TestRouteStatut:
    def test_statut_recent_reste_en_cours(self, client, projet_garde):
        identifiant, dossier = projet_garde
        _ecrire_etat(dossier, 'running')
        corps = client.get(f'/simulation_status/{identifiant}').get_json()
        assert corps['status'] == 'running'

    def test_statut_perime_devient_interrompu(self, client, projet_garde):
        identifiant, dossier = projet_garde
        _ecrire_etat(dossier, 'running', age_s=DELAI_INACTIVITE_S + 60)
        corps = client.get(f'/simulation_status/{identifiant}').get_json()
        assert corps['status'] == 'interrupted'
        assert 'interrompu' in corps['message'] and 'Relancez' in corps['message']

    def test_processus_disparu_devient_interrompu_sans_attendre(self, client, projet_garde):
        """Serveur redémarré à 44 % : le processus qui calculait n'existe plus, la page le dit aussitôt."""
        identifiant, dossier = projet_garde
        moi = identite_courante()
        fichier = _ecrire_etat(dossier, 'running')
        fichier.write_text(json.dumps({'status': 'running', 'progress': 44,
                                       'proprietaire': {**moi, 'debut': moi['debut'] - 3600}}), encoding='utf-8')
        corps = client.get(f'/simulation_status/{identifiant}').get_json()
        assert corps['status'] == 'interrupted'
        assert client.post('/run_auto_workflow', json={'project_id': identifiant}).status_code == 400   # relance admise

    def test_statut_illisible_ne_verrouille_pas(self, client, projet_garde):
        identifiant, dossier = projet_garde
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / 'simulation_status.json').write_text('{pas du json', encoding='utf-8')
        corps = client.get(f'/simulation_status/{identifiant}').get_json()
        assert corps['status'] == 'interrupted'


def test_lecture_pendant_un_remplacement(tmp_path, monkeypatch):
    """Fichier verrouillé un instant par sa propre réécriture : le calcul reste reconnu en cours."""
    (tmp_path / 'simulation_status.json').write_text('{"status": "running"}', encoding='utf-8')
    lire, refus = Path.read_text, [PermissionError(13, 'Accès refusé')]

    def lecture(chemin, *args, **kwargs):
        if refus:
            raise refus.pop()
        return lire(chemin, *args, **kwargs)

    monkeypatch.setattr(Path, 'read_text', lecture)
    assert simulation_en_cours(tmp_path)
    assert refus == []
