"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Migrations de la base (core/schema_base.py) : le modèle et les migrations disent la même chose, une base ancienne est
        reprise sans perdre une ligne. Sur PostgreSQL aussi quand ESSAI_POSTGRES_URL désigne une base jetable.
"""

import os
import uuid

import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from core.database import init_db
from core.models import Organization, User
from core.schema_base import BaseIncompatible, ecarts, mettre_a_jour, version_actuelle, version_attendue


@pytest.fixture(params=["sqlite", "postgresql"])
def moteur(request, tmp_path):
    if request.param == "sqlite":
        m = create_engine(f"sqlite:///{(tmp_path / 'essai.sqlite3').as_posix()}")
        yield m
        m.dispose()
        return
    if not os.environ.get("ESSAI_POSTGRES_URL"):
        pytest.skip("aucune base PostgreSQL d'essai")
    url, nom = make_url(os.environ["ESSAI_POSTGRES_URL"]), f"schema_{uuid.uuid4().hex[:8]}"
    administration = create_engine(url, isolation_level="AUTOCOMMIT")
    with administration.connect() as c:
        c.execute(text(f"CREATE DATABASE {nom}"))
    m = create_engine(url.set(database=nom))
    yield m
    m.dispose()
    with administration.connect() as c:
        c.execute(text(f"DROP DATABASE {nom} WITH (FORCE)"))
    administration.dispose()


def test_modele_et_migrations_identiques(moteur):
    """Échoue si core/models.py change sans migration : `alembic revision --autogenerate -m "…"`."""
    assert mettre_a_jour(moteur) is True
    with moteur.connect() as c:
        assert ecarts(c) == []
        assert version_actuelle(c) == version_attendue()
    assert mettre_a_jour(moteur) is False


def test_base_anterieure_aux_migrations_reprise_sans_perte(moteur):
    mettre_a_jour(moteur)
    with sessionmaker(bind=moteur)() as s:
        s.add_all([Organization(name="Régie autonome des eaux", slug="regie-ancienne"),
                   User(email="direction.technique@regie-eaux.test", password_hash="x")])
        s.commit()
    with moteur.begin() as c:   # base telle que créée avant ces évolutions, et sans numéro de version
        c.execute(text("DROP TABLE alembic_version"))
        c.execute(text("DROP TABLE purchase_orders"))
        for table, colonne in (("organizations", "billing_status"), ("organizations", "org_type"),
                               ("organizations", "license_valid_until"), ("users", "email_verified")):
            c.execute(text(f"ALTER TABLE {table} DROP COLUMN {colonne}"))
        c.execute(text("CREATE TABLE simulation_kpis (valeur INTEGER)"))
        c.execute(text("INSERT INTO simulation_kpis VALUES (7)"))

    mettre_a_jour(moteur)

    with sessionmaker(bind=moteur)() as s:
        org = s.scalars(select(Organization)).one()
        assert (org.name, org.billing_status, org.org_type, org.license_valid_until) == (
            "Régie autonome des eaux", "trial", "bet", None)
        assert s.scalars(select(User)).one().email_verified is False
    with moteur.connect() as c:
        assert ecarts(c) == []
        assert inspect(c).has_table("purchase_orders")
        assert c.scalar(text("SELECT valeur FROM simulation_kpis")) == 7


def test_demarrage_de_l_application_pose_la_version(moteur):
    init_db(moteur)
    init_db(moteur)
    with moteur.connect() as c:
        assert version_actuelle(c) == version_attendue()


def _base_plus_recente(moteur, *evolutions):
    mettre_a_jour(moteur)
    with moteur.begin() as c:
        for e in evolutions:
            c.execute(text(e))
        c.execute(text("UPDATE alembic_version SET version_num = '9999'"))


def test_retour_a_une_version_anterieure_du_code(moteur):
    """La base garde les ajouts de la version plus récente : le code antérieur démarre, sans toucher à la base."""
    _base_plus_recente(moteur, "ALTER TABLE organizations ADD COLUMN ajout_futur VARCHAR(20)",
                       "ALTER TABLE organizations ADD COLUMN compteur_futur INTEGER NOT NULL DEFAULT 0", "CREATE TABLE table_future (id INTEGER)")
    assert mettre_a_jour(moteur) is False
    with sessionmaker(bind=moteur)() as s:
        s.add(Organization(name="Régie", slug="regie-retour"))
        s.commit()
    with moteur.connect() as c:
        assert version_actuelle(c) == "9999"


def test_retour_impossible_dit_ce_qui_manque(moteur):
    _base_plus_recente(moteur, "ALTER TABLE organizations RENAME COLUMN slug TO identifiant")
    with pytest.raises(BaseIncompatible) as refus:
        mettre_a_jour(moteur)
    assert "organizations.slug absente" in str(refus.value) and "organizations.identifiant obligatoire" in str(refus.value)
