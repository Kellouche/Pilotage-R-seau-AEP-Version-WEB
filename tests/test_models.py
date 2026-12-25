"""
Tests unitaires pour les modèles de données multi-tenant (core/models.py).
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from core.database import get_db_session, init_db
from core.models import (
    AuditLog,
    Base,
    Job,
    Membership,
    Organization,
    Project,
    Scenario,
    Simulation,
    UsageCounter,
    User,
)


@pytest.fixture
def db_engine():
    """Crée un moteur SQLite en mémoire isolé pour chaque test."""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db_session(db_engine):
    """Fournit une session de test connectée au moteur SQLite en mémoire."""
    factory = sessionmaker(bind=db_engine, expire_on_commit=False)
    session = factory()
    yield session
    session.close()


def test_organization_and_user_creation(db_session):
    """Vérifie la création d'une organisation et d'un utilisateur avec adhésion."""
    org = Organization(name="SIAEP Nord", slug="siaep-nord", billing_plan="pro")
    user = User(email="ingenieur@siaep-nord.fr", password_hash="$argon2id$fake_hash", full_name="Karim Mansour")
    db_session.add_all([org, user])
    db_session.commit()

    assert org.id is not None
    assert user.id is not None
    assert user.is_authenticated is True
    assert user.get_id().partition("|")[0] == str(user.id)

    # Adhésion avec rôle
    membership = Membership(org_id=org.id, user_id=user.id, role="admin")
    db_session.add(membership)
    db_session.commit()

    assert len(org.memberships) == 1
    assert org.memberships[0].role == "admin"
    assert org.memberships[0].user.email == "ingenieur@siaep-nord.fr"


def test_project_multi_tenant_isolation(db_session):
    """Vérifie l'unicité du slug de projet par organisation (multi-tenant)."""
    org1 = Organization(name="Régie A", slug="regie-a")
    org2 = Organization(name="Régie B", slug="regie-b")
    db_session.add_all([org1, org2])
    db_session.commit()

    # Le même slug de projet peut exister dans deux organisations différentes
    p1 = Project(org_id=org1.id, slug="reseau-centre", name="Réseau Centre A")
    p2 = Project(org_id=org2.id, slug="reseau-centre", name="Réseau Centre B")
    db_session.add_all([p1, p2])
    db_session.commit()
    assert p1.id != p2.id

    # En revanche, un doublon dans la même organisation est rejeté
    p_duplicate = Project(org_id=org1.id, slug="reseau-centre", name="Doublon Réseau")
    db_session.add(p_duplicate)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_scenarios_and_simulations_cascade(db_session):
    """Vérifie la relation projet -> scénarios -> simulations et la suppression en cascade."""
    org = Organization(name="Régie C", slug="regie-c")
    db_session.add(org)
    db_session.commit()

    prj = Project(org_id=org.id, slug="zone-est", name="Zone Est")
    db_session.add(prj)
    db_session.commit()

    scen = Scenario(
        project_id=prj.id,
        name="Pointe Eté",
        config={"pressureMin": 25.0, "seuil": 25.0}
    )
    sim = Simulation(
        project_id=prj.id,
        scenario_name="Pointe Eté",
        status="completed",
        summary_kpis={"min_pressure_m": 22.4, "max_velocity_ms": 1.45}
    )
    db_session.add_all([scen, sim])
    db_session.commit()

    assert len(prj.scenarios) == 1
    assert len(prj.simulations) == 1
    assert prj.scenarios[0].config["pressureMin"] == 25.0

    # Suppression du projet -> cascade sur scénarios et simulations
    db_session.delete(prj)
    db_session.commit()

    assert db_session.query(Scenario).filter_by(project_id=prj.id).count() == 0
    assert db_session.query(Simulation).filter_by(project_id=prj.id).count() == 0


def test_job_and_usage_counter(db_session):
    """Vérifie les jobs asynchrones et les compteurs d'usage."""
    org = Organization(name="Régie D", slug="regie-d")
    db_session.add(org)
    db_session.commit()

    job = Job(
        org_id=org.id,
        job_type="simulation",
        status="running",
        progress=45,
        message="Simulation hydraulique en cours..."
    )
    counter = UsageCounter(
        org_id=org.id,
        period="2026-10",
        metric="simulations_count",
        value=1
    )
    audit = AuditLog(
        org_id=org.id,
        action="simulation.launch",
        target_type="project",
        target_id="proj-123",
        details={"scenario": "normal"}
    )
    db_session.add_all([job, counter, audit])
    db_session.commit()

    assert job.id is not None
    assert counter.value == 1
    assert audit.action == "simulation.launch"
