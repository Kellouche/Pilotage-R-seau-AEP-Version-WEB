"""
Tests unitaires pour Phase 2.2 : Exécution découplée des tâches de simulation (core/tasks).
"""

from unittest.mock import patch, MagicMock
from pathlib import Path
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.models import Base, Organization, Project, Job
from core.jobs import create_job, get_job_info
from core.processus_epanet import ErreurTache
from core.tasks.simulation_tasks import (
    execute_simulation_task,
    execute_auto_workflow_task,
)


@pytest.fixture
def tasks_db(monkeypatch, tmp_path):
    """Session de test pour les tâches avec DB SQLite isolée."""
    db_file = tmp_path / "test_tasks.db"
    db_url = f"sqlite:///{db_file}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("FLASK_ENV", "testing")

    import core.database
    engine = create_engine(db_url, echo=False)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    monkeypatch.setattr(core.database, "_engine", engine)
    monkeypatch.setattr(core.database, "_session_factory", session_factory)

    with session_factory() as session:
        org = Organization(name="Org Tasks", slug="org-tasks")
        session.add(org)
        session.flush()

        proj = Project(org_id=org.id, slug="reseau-tasks-test", name="Réseau Tasks Test")
        session.add(proj)
        session.commit()

        yield session, org, proj


def test_execute_simulation_task_success(tasks_db):
    session, org, proj = tasks_db

    job = create_job(
        session=session,
        org_id=org.id,
        project_id=proj.id,
        job_type="simulation",
    )

    with patch("core.tasks.simulation_tasks.executer_suivi") as mock_run, \
         patch("core.tasks.simulation_tasks.load_results") as mock_load:
        mock_run.return_value = {"status": "ok"}
        mock_load.return_value = {"kpis": {"pression_moyenne": 35.2}}

        res = execute_simulation_task(
            job_id=job.id,
            project_id=proj.slug,
            inp_path="tests/fixtures/mini_network.inp",
            scenario="normal",
        )

        assert res["execution_status"] == "success"
        assert res["kpis_summary"]["pression_moyenne"] == 35.2

        info = get_job_info(job.id)
        assert info["status"] == "completed"
        assert info["progress"] == 100

        # Vérifier l'enregistrement dans la table simulations
        from sqlalchemy import select
        from core.models import Simulation
        sim_record = session.execute(
            select(Simulation).where(Simulation.project_id == proj.id)
        ).scalar_one_or_none()
        assert sim_record is not None
        assert sim_record.status == "completed"
        assert sim_record.summary_kpis["pression_moyenne"] == 35.2


def test_execute_simulation_task_failure(tasks_db):
    session, org, proj = tasks_db

    job = create_job(
        session=session,
        org_id=org.id,
        project_id=proj.id,
        job_type="simulation",
    )

    with patch("core.tasks.simulation_tasks.executer_suivi") as mock_run:
        mock_run.side_effect = ErreurTache("RuntimeError", "Erreur réseau hydraulique non connexe")

        with pytest.raises(RuntimeError, match="Erreur réseau hydraulique"):
            execute_simulation_task(
                job_id=job.id,
                project_id=proj.slug,
                inp_path="nonexistent.inp",
            )

        info = get_job_info(job.id)
        assert info["status"] == "failed"
        assert "Erreur réseau hydraulique" in info["error_message"]
