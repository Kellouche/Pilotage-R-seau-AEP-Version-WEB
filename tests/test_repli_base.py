"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Base injoignable : repli sur un fichier SQLite en développement, jamais en production.
"""

from types import SimpleNamespace

import pytest

import core.database as base

INJOIGNABLE = 'sqlite:///dossier/absent/base.db'


@pytest.fixture(autouse=True)
def moteur_neuf(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('DATABASE_URL', INJOIGNABLE)
    for nom in ('_engine', '_session_factory', '_current_db_url'):
        monkeypatch.setattr(base, nom, None)


def _environnement(monkeypatch, nom):
    monkeypatch.setattr(base, 'get_config', lambda *_: SimpleNamespace(
        ENVIRONMENT=nom, DATABASE_URL=INJOIGNABLE, SQLALCHEMY_DATABASE_URI=INJOIGNABLE,
        get_database_url=lambda: INJOIGNABLE))


def test_developpement_replie_sur_sqlite(monkeypatch):
    _environnement(monkeypatch, 'development')
    moteur = base.get_db_engine()
    assert str(moteur.url) == 'sqlite:///hydropilot_local.db'
    moteur.dispose()


def test_production_ne_replie_jamais(monkeypatch, tmp_path):
    _environnement(monkeypatch, 'production')
    with pytest.raises(Exception, match='unable to open'):
        base.get_db_engine()
    assert base._engine is None
    assert not (tmp_path / 'hydropilot_local.db').exists()
