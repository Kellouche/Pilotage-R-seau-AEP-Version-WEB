"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Journaux : une ligne JSON par événement en production, reliée à sa requête et à son calcul.
"""

import json
import logging

import pytest
from flask import Flask

from core import journalisation as j


@pytest.fixture(autouse=True)
def journal_retabli(monkeypatch):
    racine = logging.getLogger()
    avant = racine.handlers[:], racine.level
    monkeypatch.delenv('LOG_FORMAT', raising=False)
    monkeypatch.delenv('LOG_LEVEL', raising=False)
    yield
    racine.handlers[:], niveau = avant
    racine.setLevel(niveau)


def _lignes(capsys):
    return [json.loads(ligne) for ligne in capsys.readouterr().out.splitlines() if ligne.startswith('{')]


@pytest.fixture
def client():
    app = Flask('essai')
    j.installer(app)

    @app.route('/panne')
    def panne():
        logging.getLogger('essai').warning('dans la requête')
        return 'erreur', 500

    @app.route('/bon')
    def bon():
        return 'ok'
    return app.test_client()


def test_json_en_production_texte_ailleurs(monkeypatch, capsys):
    j.configurer(production=True)
    logging.getLogger('essai').info('é « bonjour »')
    ligne, = _lignes(capsys)
    assert ligne['message'] == 'é « bonjour »' and ligne['niveau'] == 'INFO' and 'request_id' not in ligne
    j.configurer(production=False)
    logging.getLogger('essai').info('simple')
    assert capsys.readouterr().out == '[INFO] simple\n'
    monkeypatch.setenv('LOG_FORMAT', 'texte')
    monkeypatch.setenv('LOG_LEVEL', 'inconnu')
    j.configurer(production=True)
    logging.getLogger('essai').info('forcé')
    assert capsys.readouterr().out == '[INFO] forcé\n'


def test_une_requete_un_numero(client, capsys):
    j.configurer(production=True)
    reponse = client.get('/panne?contact=prive@regie-eaux.dz')
    lignes = _lignes(capsys)
    assert {ligne['request_id'] for ligne in lignes} == {reponse.headers['X-Request-ID']}
    assert lignes[-1]['message'] == 'Réponse 500 : GET /panne'   # sans les paramètres de l'adresse
    assert client.get('/bon').headers['X-Request-ID'] != reponse.headers['X-Request-ID']
    assert j.requete.get() is None


@pytest.mark.parametrize('recu, garde', [('a1b2c3d4-e5f6', True), ('court', False), ('x' * 65, False), ('faux"}{"niveau":1', False)])
def test_numero_recu_du_serveur_frontal(client, recu, garde):
    assert (client.get('/bon', headers={'X-Request-ID': recu}).headers['X-Request-ID'] == recu) is garde


def test_un_calcul_porte_son_numero(capsys):
    j.configurer(production=True)

    @j.suivre_travail
    def calcul(job_id, valeur):
        logging.getLogger('essai').info('en cours')
        raise ValueError(valeur)

    with pytest.raises(ValueError):
        calcul(job_id='simulation-1', valeur='x')
    logging.getLogger('essai').info('après')
    assert [ligne.get('job_id') for ligne in _lignes(capsys)] == ['simulation-1', None]


def test_trace_sur_une_seule_ligne(capsys):
    j.configurer(production=True)
    try:
        1 / 0
    except ZeroDivisionError:
        logging.getLogger('essai').exception('échec')
    ligne, = _lignes(capsys)
    assert 'ZeroDivisionError' in ligne['erreur']


def test_adresses_masquees_en_production(capsys):
    j.configurer(production=True)
    try:
        raise ValueError('refusé pour directeur@regie-eaux.dz')
    except ValueError:
        logging.getLogger('essai').exception('Échec pour : %s', 'direction.technique@regie-eaux.dz')
    ligne, = _lignes(capsys)
    assert ligne['message'] == 'Échec pour : d…@regie-eaux.dz'
    assert 'd…@regie-eaux.dz' in ligne['erreur'] and 'directeur@' not in ligne['erreur']


@pytest.mark.parametrize('texte', ['200 GET /projects', 'N1@J2', 'Q = 3.5 l/s @ 12 h', 'a@b'])
def test_le_reste_n_est_pas_touche(texte):
    assert j.masquer(texte) == texte
