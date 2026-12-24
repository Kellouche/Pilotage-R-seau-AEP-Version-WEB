"""
Tests unitaires pour Phase 2.2 : Exécution découplée des tâches de simulation (core/tasks).
"""

import json
from unittest.mock import patch, MagicMock
from pathlib import Path
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.models import Base, Organization, Project, Job
from core.jobs import create_job, get_job_info
from core.processus_epanet import ErreurTache
from core.tasks.simulation_tasks import execute_simulation_task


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


def test_execute_simulation_task_success(tasks_db, tmp_path, monkeypatch):
    """Fichier de résultats de forme réelle : la synthèse (« summary ») est lue au début, la suite jamais."""
    session, org, proj = tasks_db
    dossier = tmp_path / "projects" / proj.slug
    dossier.mkdir(parents=True)
    (dossier / "results_core.json").write_text(json.dumps({
        "project_info": {"name": proj.slug}, "summary": {"pression_moyenne": 35.2},
        "simulation": {"series": ["x" * 1000] * 2000},   # une suite lourde, jamais relue
    }), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    lectures_completes = []
    import core.results_manager as gestion
    monkeypatch.setattr(gestion, "load_results", lambda *a, **k: lectures_completes.append(a))

    job = create_job(
        session=session,
        org_id=org.id,
        project_id=proj.id,
        job_type="simulation",
    )

    with patch("core.tasks.simulation_tasks.executer_suivi") as mock_run:
        mock_run.return_value = {"status": "ok"}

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
        assert lectures_completes == []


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


@pytest.fixture
def worker():
    """Le worker prend la main sur l'arrêt du processus à l'import : rendu après le test."""
    import signal
    anciens = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
    from core import worker as module
    yield module
    for s, gestionnaire in anciens.items():
        signal.signal(s, gestionnaire)


def test_worker_traite_plusieurs_calculs_en_attente(tasks_db, worker):
    session, org, proj = tasks_db
    premier, second = (create_job(session=session, org_id=org.id, project_id=proj.id, job_type="simulation").id
                       for _ in range(2))
    with patch.object(worker, "execute_simulation_task") as execution:
        assert worker.process_next_job() and worker.process_next_job()
        assert worker.process_next_job() is False
    assert [a.kwargs["job_id"] for a in execution.call_args_list] == [premier, second]


def test_worker_refuse_un_type_inconnu(tasks_db, worker):
    session, org, proj = tasks_db
    job = create_job(session=session, org_id=org.id, project_id=proj.id, job_type="auto_workflow")
    assert worker.process_next_job() is True
    info = get_job_info(job.id)
    assert info["status"] == "failed" and "auto_workflow" in info["error_message"]
