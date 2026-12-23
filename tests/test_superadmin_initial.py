"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Tests du premier compte super-administrateur : en production, aucun compte n'est créé sans
        adresse et mot de passe fournis, ni avec le mot de passe de développement publié.
"""

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from core.auth import verify_password
from core.database import MOT_DE_PASSE_DEV, init_db
from core.models import User


@pytest.fixture
def base(monkeypatch, tmp_path):
    monkeypatch.delenv('ADMIN_EMAIL', raising=False)
    monkeypatch.delenv('ADMIN_PASSWORD', raising=False)
    moteur = create_engine(f"sqlite:///{(tmp_path / 'admin.db').as_posix()}")
    yield moteur
    moteur.dispose()


def _superadmins(moteur):
    with Session(moteur) as session:
        return session.execute(select(User).where(User.is_superadmin.is_(True))).scalars().all()


@pytest.mark.parametrize('email, mot_de_passe', [
    (None, None),
    ('chef@regie.test', None),
    ('chef@regie.test', MOT_DE_PASSE_DEV),
    (None, 'UnSecretPropre#2026'),
])
def test_production_sans_identifiants_propres_aucun_compte(base, monkeypatch, email, mot_de_passe):
    if email:
        monkeypatch.setenv('ADMIN_EMAIL', email)
    if mot_de_passe:
        monkeypatch.setenv('ADMIN_PASSWORD', mot_de_passe)
    init_db(base, production=True)
    assert _superadmins(base) == []


def test_production_avec_identifiants_propres(base, monkeypatch):
    monkeypatch.setenv('ADMIN_EMAIL', 'Chef@Regie.test')
    monkeypatch.setenv('ADMIN_PASSWORD', 'UnSecretPropre#2026')
    init_db(base, production=True)
    (compte,) = _superadmins(base)
    assert compte.email == 'chef@regie.test'
    assert verify_password(compte.password_hash, 'UnSecretPropre#2026')


def test_developpement_garde_le_compte_local(base):
    init_db(base)
    assert len(_superadmins(base)) == 1
