"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-10-25
Date de modification : 2026-12-25
Objet : Gestionnaire unifié des tâches asynchrones et cycle de vie des Jobs (ADR 0003).
        Un travail annulé reste annulé : aucune progression tardive ne le remet « en cours ».
        Un travail « running » porte dans result_refs['proprietaire'] l'identité du processus qui le mène ;
        s'il a perdu ce processus, il est clos « interrompu » et jamais relancé sans l'utilisateur.
"""

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from core.database import get_db_session
from core.etat_calcul import DELAI_INACTIVITE_S, ecrire_etat, lire_etat
from core.identite_processus import identite_courante, processus_disparu
from core.models import Job, Project

logger = logging.getLogger("hydropilot.jobs")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def create_job(
    session: Session,
    org_id: str,
    project_id: str,
    job_type: str,
    payload: Optional[Dict[str, Any]] = None,
    status: str = "pending",
    job_id: Optional[str] = None,
) -> Job:
    """
    Crée et enregistre un nouveau Job dans la base relationnelle.
    « pending » : confié au worker. « running » : mené par le processus appelant, à son nom, pour que
    le worker ne le calcule pas une seconde fois.
    """
    refs = dict(payload or {})
    if status == "running":
        refs["proprietaire"] = identite_courante()
    job = Job(
        **({"id": job_id} if job_id else {}),
        org_id=org_id,
        project_id=project_id,
        job_type=job_type,
        status=status,
        progress=0,
        message="En attente d'exécution" if status == "pending" else "Initialisation...",
        result_refs=refs,
        created_at=_utc_now(),
    )
    session.add(job)
    session.commit()
    logger.info("Job créé : id=%s type=%s projet=%s org=%s", job.id, job_type, project_id, org_id)
    return job


def _lire_etat_disque(slug: Optional[str]) -> Dict[str, Any]:
    return lire_etat(f"projects/{slug}") if slug else {}


MESSAGE_INTERROMPU = "Calcul interrompu par un arrêt du serveur ou du worker : relancez la simulation."


def _marquer_interrompu(job: Job) -> None:
    job.status = "failed"
    job.message = job.error_message = MESSAGE_INTERROMPU


def clore_jobs_abandonnes(session, project_id: str) -> int:
    """Clôt les travaux restés « running » d'un projet dont aucun calcul ne tourne (serveur coupé)."""
    travaux = session.execute(
        select(Job).where(Job.project_id == project_id, Job.status == "running")
    ).scalars().all()
    for job in travaux:
        _marquer_interrompu(job)
    session.commit()
    return len(travaux)


def travail_abandonne(job: Job, maintenant: Optional[datetime] = None) -> bool:
    """Vrai si ce travail « running » a perdu son processus ou ne donne plus signe de vie."""
    if processus_disparu((job.result_refs or {}).get("proprietaire")):
        return True
    vu = job.updated_at
    if vu is None:
        return True
    if vu.tzinfo is None:   # SQLite rend des dates sans fuseau
        vu = vu.replace(tzinfo=timezone.utc)
    return (maintenant or _utc_now()) - vu >= timedelta(seconds=DELAI_INACTIVITE_S)


def clore_travaux_interrompus(maintenant: Optional[datetime] = None) -> int:
    """
    Clôt « interrompu » tout travail resté « running » dont le processus a disparu (redémarrage du serveur
    ou du worker) ou qui ne donne plus signe de vie. Un travail vivant, ici ou ailleurs, n'est jamais touché ;
    aucun n'est relancé automatiquement (pas de calcul que l'utilisateur n'a pas demandé).
    """
    with get_db_session() as session:
        travaux = session.execute(select(Job).where(Job.status == "running")).scalars().all()
        clos = [job for job in travaux if travail_abandonne(job, maintenant)]
        for job in clos:
            logger.warning("Travail interrompu clos : id=%s projet=%s", job.id, job.project_id)
            _marquer_interrompu(job)
        session.commit()
        return len(clos)


def _annule_sur_disque(job_id: str, slug: Optional[str]) -> bool:
    etat = _lire_etat_disque(slug)
    return etat.get("status") == "cancelled" and etat.get("job_id") == job_id


def calcul_annule(job_id: str, project_slug: Optional[str] = None) -> bool:
    """L'arrêt de ce travail a été demandé (fichier d'état du projet ou base de données)."""
    if _annule_sur_disque(job_id, project_slug):
        return True
    try:
        with get_db_session() as session:
            job = session.get(Job, job_id)
            return bool(job and job.status == "cancelled")
    except Exception as exc:
        logger.warning("État du job %s illisible : %s", job_id, exc)
        return False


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
    annule_sur_disque = _annule_sur_disque(job_id, project_slug)
    with get_db_session() as session:
        job = session.get(Job, job_id)
        if not job:
            logger.warning("Tentative de mise à jour d'un job introuvable : %s", job_id)
            slug = project_slug
            if slug and not annule_sur_disque:
                project_path = Path(f"projects/{slug}")
                if project_path.exists():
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
                        ecrire_etat(project_path, status_dict)
                    except Exception as e:
                        logger.warning("Échec écriture simulation_status.json pour %s : %s", slug, e)
            return None

        if job.status == "cancelled" or annule_sur_disque:
            # L'annulation est définitive : on aligne seulement la base et le fichier d'état.
            if job.status != "cancelled":
                job.status = "cancelled"
                job.message = job.error_message = _lire_etat_disque(project_slug).get("message") or "Annulé par l'utilisateur"
                session.commit()
            progress = message = error_message = result_payload = None
            etat = _lire_etat_disque(project_slug)
            # Rien à écrire si le fichier est déjà à jour ou décrit un calcul plus récent.
            synchroniser = etat.get("job_id") == job.id and etat.get("status") != "cancelled"
        else:
            synchroniser = True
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

        job.updated_at = now   # signe de vie, même sans avancée : lu par le quota de calculs simultanés
        session.commit()

        # Synchronisation du fichier simulation_status.json existant
        slug = (project_slug or job.project_id) if synchroniser else None
        if slug:
            project_path = Path(f"projects/{slug}")
            if project_path.exists():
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
                    ecrire_etat(project_path, status_dict)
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
                try:
                    ecrire_etat(project_path, {
                        "job_id": job.id,
                        "status": "cancelled",
                        "progress": job.progress,
                        "message": reason,
                        "error": reason,
                        "updated_at": _utc_now().isoformat(),
                    })
                except Exception:
                    pass
        return True
