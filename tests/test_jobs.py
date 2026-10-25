"""
Tests unitaires pour Phase 2.1 : Gestionnaire de Jobs & Suivi d'Avancement Asynchrone.
"""

import json
from pathlib import Path
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.models import Base, Organization, Project, Job
from core.jobs import (
    create_job,
    update_job_progress,
    get_job_info,
    list_project_jobs,
)


@pytest.fixture
def job_db(monkeypatch, tmp_path):
    """Session de test pour les jobs avec DB SQLite isolée."""
    db_file = tmp_path / "test_jobs.db"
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
        org = Organization(name="Test Org Jobs", slug="test-org-jobs")
        session.add(org)
        session.flush()

        proj = Project(org_id=org.id, slug="reseau-test-jobs", name="Réseau Test Jobs")
        session.add(proj)
        session.commit()

        yield session, org, proj


def test_create_and_update_job(job_db, tmp_path, monkeypatch):
    session, org, proj = job_db

    # Créer un job
    job = create_job(
        session=session,
        org_id=org.id,
        project_id=proj.id,
        job_type="simulation",
        payload={"scenario": "incendie", "trials": 40},
    )

    assert job.id is not None
    assert job.status == "pending"
    assert job.progress == 0
    assert job.job_type == "simulation"

    # Simuler un projet sur disque pour tester la double écriture simulation_status.json
    project_dir = Path("projects/reseau-test-jobs")
    project_dir.mkdir(parents=True, exist_ok=True)

    try:
        # Mise à jour du progrès
        res = update_job_progress(
            job_id=job.id,
            progress=50,
            message="Calcul de pertes de charge...",
            status="running",
            project_slug="reseau-test-jobs",
        )

        assert res["status"] == "running"
        assert res["progress"] == 50
        assert "pertes de charge" in res["message"]

        # Vérifier que simulation_status.json a été mis à jour
        status_file = project_dir / "simulation_status.json"
        assert status_file.exists()
        with open(status_file, "r", encoding="utf-8") as f:
            disk_status = json.load(f)
        assert disk_status["status"] == "running"
        assert disk_status["progress"] == 50

        # Terminer le job avec succès
        res_done = update_job_progress(
            job_id=job.id,
            progress=100,
            message="Simulation terminée avec succès",
            status="completed",
            result_payload={"kpis_count": 23, "duration_s": 1.45},
            project_slug="reseau-test-jobs",
        )

        assert res_done["status"] == "completed"
        assert res_done["progress"] == 100

        # Vérifier get_job_info
        info = get_job_info(job.id)
        assert info["status"] == "completed"
        assert info["progress"] == 100
        assert info["result_refs"]["kpis_count"] == 23

        # Vérifier list_project_jobs
        history = list_project_jobs(proj.id)
        assert len(history) == 1
        assert history[0]["id"] == job.id

    finally:
        import shutil
        shutil.rmtree(project_dir, ignore_errors=True)


def test_cancel_job(job_db):
    from core.jobs import cancel_job
    session, org, proj = job_db

    job = create_job(
        session=session,
        org_id=org.id,
        project_id=proj.id,
        job_type="simulation",
    )

    assert cancel_job(job.id, reason="Demande utilisateur") is True
    info = get_job_info(job.id)
    assert info["status"] == "cancelled"
    assert "Demande utilisateur" in info["message"]

    # Annulation d'un job déjà annulé -> False
    assert cancel_job(job.id) is False
