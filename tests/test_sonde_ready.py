"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Sonde /ready : elle interroge vraiment la base et le stockage, sans rien révéler de leur adresse ;
        un stockage injoignable n'est jamais pris pour un artefact absent.
"""

from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from app import app
from core.storage import LocalStore, S3Store, StorageError, get_storage
from web_core import web_routes_misc

SECRET = 'postgresql://compte:motdepasse@hote-interne/base'


@pytest.fixture
def s3():
    with patch('boto3.client') as fabrique:
        fabrique.return_value = MagicMock()
        yield S3Store(bucket_name='compartiment')


def _panne(*_args, **_kwargs):
    raise RuntimeError(SECRET)


def test_pret(monkeypatch, tmp_path):
    monkeypatch.setattr(web_routes_misc, 'get_storage', lambda: LocalStore(tmp_path))
    reponse = app.test_client().get('/ready')
    assert reponse.status_code == 200
    assert reponse.get_json()['checks'] == {'database': 'connected', 'storage': 'LocalStore'}


@pytest.mark.parametrize('nom, cle', [('get_db_session', 'database'), ('get_storage', 'storage')])
def test_panne_signalee_sans_details(monkeypatch, nom, cle):
    monkeypatch.setattr(web_routes_misc, nom, _panne)
    reponse = app.test_client().get('/ready')
    assert reponse.status_code == 503 and reponse.get_json()['checks'][cle] == 'unavailable'
    assert 'hote-interne' not in reponse.get_data(as_text=True)


def test_stockage_injoignable_rend_non_pret(monkeypatch, s3):
    s3.client.head_bucket.side_effect = EndpointConnectionError(endpoint_url='http://hote-interne:9000')
    monkeypatch.setattr(web_routes_misc, 'get_storage', lambda: s3)
    reponse = app.test_client().get('/ready')
    assert reponse.status_code == 503 and 'hote-interne' not in reponse.get_data(as_text=True)


def test_absent_n_est_pas_injoignable(s3):
    s3.client.head_object.side_effect = ClientError({'Error': {'Code': '404', 'Message': 'Not Found'}}, 'HeadObject')
    assert s3.exists('org/projet/results_core.json') is False
    for panne in (ClientError({'Error': {'Code': '503', 'Message': ''}}, 'HeadObject'), EndpointConnectionError(endpoint_url='http://x')):
        s3.client.head_object.side_effect = panne
        with pytest.raises(StorageError):
            s3.exists('org/projet/results_core.json')


def test_dossier_local_disparu(tmp_path):
    store = LocalStore(tmp_path / 'artefacts')
    store.verifier()
    (tmp_path / 'artefacts').rmdir()
    with pytest.raises(StorageError):
        store.verifier()


def test_cles_d_acces_de_env_example(monkeypatch):
    for nom in ('AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY'):
        monkeypatch.delenv(nom, raising=False)
    monkeypatch.setenv('S3_ACCESS_KEY_ID', 'cle')
    monkeypatch.setenv('S3_SECRET_ACCESS_KEY', 'secret')
    with patch('boto3.client') as fabrique:
        get_storage(backend='s3')
    assert fabrique.call_args.kwargs['aws_access_key_id'] == 'cle'
    assert fabrique.call_args.kwargs['aws_secret_access_key'] == 'secret'
