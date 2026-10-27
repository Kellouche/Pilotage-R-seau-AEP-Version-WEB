"""
Module core.jobs : Gestionnaire unifié des tâches asynchrones et cycle de vie des Jobs pour HydroPilot SaaS.
Conforme à la Roadmap SaaS Phase 2.1 (ADR-0003 : File de Jobs & Suivi).
"""

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
from sqlalchemy import select, desc
from sqlalchemy.orm import Session

from core.database import get_db_session
from core.models import Job, Project, Organization

logger = logging.getLogger("hydropilot.jobs")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def create_job(
    session: Session,
    org_id: str,
    project_id: str,
    job_type: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Job:
    """
    Crée et enregistre un nouveau Job dans la base relationnelle.
    """
    job = Job(
        org_id=org_id,
        project_id=project_id,
        job_type=job_type,
        status="pending",
        progress=0,
        message="En attente d'exécution",
        result_refs=payload or {},
        created_at=_utc_now(),
    )
    session.add(job)
    session.commit()
    logger.info("Job créé : id=%s type=%s projet=%s org=%s", job.id, job_type, project_id, org_id)
    return job


def update_job_progress(
    job_id: str,
    progress: Optional[int] = None,
    message: Optional[str] = None,
    status: Optional[str] = None,
    result_payload: Optional[Dict[str, Any]] = None,
    error_message: Optional[str] = None,
    project_slug: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Met à jour l'état d'un Job en base de données et synchronise le fichier simulation_status.json
    pour assurer une rétro-compatibilité totale avec l'interface web existante.
    """
    now = _utc_now()
    with get_db_session() as session:
        job = session.get(Job, job_id)
        if not job:
            logger.warning("Tentative de mise à jour d'un job introuvable : %s", job_id)
            slug = project_slug
            if slug:
                project_path = Path(f"projects/{slug}")
                if project_path.exists():
                    status_file = project_path / "simulation_status.json"
                    try:
                        status_dict = {
                            "job_id": job_id,
                            "status": status or "running",
                            "progress": max(0, min(100, int(progress))) if progress is not None else 0,
                            "message": str(message) if message is not None else "",
                            "error": str(error_message) if error_message is not None else None,
                            "updated_at": now.isoformat(),
                        }
                        if result_payload:
                            status_dict["result"] = result_payload
                        with open(status_file, "w", encoding="utf-8") as f:
                            json.dump(status_dict, f, ensure_ascii=False, indent=2)
                    except Exception as e:
                        logger.warning("Échec écriture simulation_status.json pour %s : %s", slug, e)
            return None

        if status:
            job.status = status

        if progress is not None:
            job.progress = max(0, min(100, int(progress)))

        if message is not None:
            job.message = str(message)

        if error_message is not None:
            job.error_message = str(error_message)

        if result_payload:
            job.result_refs = result_payload

        session.commit()

        # Synchronisation du fichier simulation_status.json existant
        slug = project_slug or job.project_id
        if slug:
            project_path = Path(f"projects/{slug}")
            if project_path.exists():
                status_file = project_path / "simulation_status.json"
                try:
                    status_dict = {
                        "job_id": job.id,
                        "status": job.status,
                        "progress": job.progress,
                        "message": job.message,
                        "error": job.error_message,
                        "updated_at": now.isoformat(),
                    }
                    if job.result_refs:
                        status_dict["result"] = job.result_refs
                    with open(status_file, "w", encoding="utf-8") as f:
                        json.dump(status_dict, f, ensure_ascii=False, indent=2)
                except Exception as e:
                    logger.warning("Échec écriture simulation_status.json pour %s : %s", slug, e)

        return {
            "id": job.id,
            "status": job.status,
            "progress": job.progress,
            "message": job.message,
            "error": job.error_message,
            "result_refs": job.result_refs,
            "updated_at": job.updated_at.isoformat() if job.updated_at else now.isoformat(),
        }


def get_job_info(job_id: str) -> Optional[Dict[str, Any]]:
    """Retourne un dictionnaire représentatif de l'état du Job."""
    with get_db_session() as session:
        job = session.get(Job, job_id)
        if not job:
            return None

        return {
            "id": job.id,
            "org_id": job.org_id,
            "project_id": job.project_id,
            "job_type": job.job_type,
            "status": job.status,
            "progress": job.progress,
            "message": job.message,
            "error_message": job.error_message,
            "result_refs": job.result_refs,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "updated_at": job.updated_at.isoformat() if job.updated_at else None,
        }


def list_project_jobs(project_id: str, limit: int = 10) -> List[Dict[str, Any]]:
    """Retourne l'historique des Jobs récents d'un projet."""
    with get_db_session() as session:
        jobs = session.execute(
            select(Job)
            .where((Job.project_id == project_id) | (Job.project_id.in_(
                select(Project.id).where(Project.slug == project_id)
            )))
            .order_by(desc(Job.created_at))
            .limit(limit)
        ).scalars().all()

        return [
            {
                "id": j.id,
                "job_type": j.job_type,
                "status": j.status,
                "progress": j.progress,
                "message": j.message,
                "created_at": j.created_at.isoformat() if j.created_at else None,
                "updated_at": j.updated_at.isoformat() if j.updated_at else None,
            }
            for j in jobs
        ]


def cancel_job(job_id: str, reason: str = "Annulé par l'utilisateur") -> bool:
    """Annule un Job en cours ou en attente."""
    with get_db_session() as session:
        job = session.get(Job, job_id)
        if not job or job.status in ("completed", "failed", "cancelled"):
            return False
        job.status = "cancelled"
        job.message = reason
        job.error_message = reason
        session.commit()

        # Sync disk file
        if job.project_id:
            project_path = Path(f"projects/{job.project_id}")
            if project_path.exists():
                status_file = project_path / "simulation_status.json"
                try:
                    with open(status_file, "w", encoding="utf-8") as f:
                        json.dump({
                            "job_id": job.id,
                            "status": "cancelled",
                            "progress": job.progress,
                            "message": reason,
                            "error": reason,
                            "updated_at": _utc_now().isoformat(),
                        }, f, ensure_ascii=False, indent=2)
                except Exception:
                    pass
        return True
