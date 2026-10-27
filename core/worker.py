#!/usr/bin/env python3
"""
Module core.worker : Worker d'arrière-plan autonome pour HydroPilot SaaS.
Exécute les simulations EPANET et les tâches lourdes dans un conteneur Linux isolé.
Conforme à la Roadmap SaaS Phase 4.1 (ADR-0003 & Arbitrage Docker avant Celery lourd).
"""

import gc
import logging
import os
import signal
import sys
import time
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, and_

from core.database import get_db_session
from core.models import Job, Project
from core.tasks.simulation_tasks import (
    execute_simulation_task,
    execute_auto_workflow_task,
    execute_detailed_analysis_task,
)

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s [%(levelname)s] [worker] %(message)s",
)
logger = logging.getLogger("hydropilot.worker")

SHUTDOWN_REQUESTED = False


def _signal_handler(signum, frame):
    global SHUTDOWN_REQUESTED
    logger.info("Signal reçu (%s), arrêt ordonné du worker en cours...", signum)
    SHUTDOWN_REQUESTED = True


signal.signal(signal.SIGINT, _signal_handler)
signal.signal(signal.SIGTERM, _signal_handler)


def reset_stuck_jobs():
    """Réinitialise les jobs bloqués à l'état 'running' lors d'un crash ou redémarrage du conteneur."""
    try:
        with get_db_session() as session:
            stuck_jobs = session.execute(
                select(Job).where(Job.status == "running")
            ).scalars().all()
            for job in stuck_jobs:
                logger.warning("Job orphelin détecté au redémarrage : id=%s. Remis en attente.", job.id)
                job.status = "pending"
                job.message = "Relancé automatiquement après redémarrage du worker"
            session.commit()
    except Exception as e:
        logger.error("Erreur lors de la réinitialisation des jobs bloqués : %s", e)


def process_next_job() -> bool:
    """
    Sélectionne et exécute le prochain job en attente.
    Retourne True si un job a été traité, False s'il n'y avait aucun job.
    """
    job_id = None
    job_type = None
    project_id = None
    payload = {}

    # 1. Sélection atomique du premier job en attente
    with get_db_session() as session:
        job = session.execute(
            select(Job).where(Job.status == "pending").order_by(Job.created_at.asc()).with_for_update(skip_locked=True)
        ).scalar_one_or_none()

        if not job:
            return False

        job.status = "running"
        job.message = "Prise en charge par le worker conteneurisé..."
        job.updated_at = datetime.now(timezone.utc)
        session.commit()

        job_id = job.id
        job_type = job.job_type
        project_id = job.project_id
        payload = dict(job.result_refs or {})

    logger.info("Traitement du Job id=%s type=%s projet=%s", job_id, job_type, project_id)

    # 2. Exécution selon le type
    try:
        inp_path = payload.get("inp_path")
        scenario = payload.get("scenario", "normal")
        config_overrides = payload.get("config_overrides", {})

        if job_type == "simulation":
            execute_simulation_task(
                job_id=job_id,
                project_id=project_id,
                inp_path=inp_path,
                scenario=scenario,
                config_overrides=config_overrides,
                doc_thresholds_applied=payload.get("doc_thresholds_applied", False),
                simulation_mode=payload.get("simulation_mode"),
                readiness_gate=payload.get("readiness_gate"),
            )
        elif job_type == "auto_workflow":
            execute_auto_workflow_task(
                job_id=job_id,
                project_id=project_id,
                inp_path=inp_path,
                scenario=scenario,
                config_overrides=config_overrides,
            )
        elif job_type == "detailed_analysis":
            execute_detailed_analysis_task(
                job_id=job_id,
                project_id=project_id,
                inp_path=inp_path,
                scenario=scenario,
                config_overrides=config_overrides,
            )
        else:
            logger.error("Type de job inconnu : %s pour job_id=%s", job_type, job_id)
            with get_db_session() as session:
                j = session.get(Job, job_id)
                if j:
                    j.status = "failed"
                    j.error_message = f"Type de tâche inconnu : {job_type}"
                    session.commit()

        logger.info("Job id=%s terminé avec succès.", job_id)

    except Exception as e:
        logger.exception("Échec exécution job_id=%s : %s", job_id, e)
        # La mise à jour de l'échec est déjà gérée par execute_*_task
    finally:
        gc.collect()

    return True


def run_worker_loop():
    """Boucle principale d'écoute et de traitement des tâches."""
    poll_interval = float(os.environ.get("WORKER_POLL_INTERVAL", "2.0"))
    logger.info("=== Démarrage HydroPilot Worker (PID %d, intervalle %.1fs) ===", os.getpid(), poll_interval)

    reset_stuck_jobs()

    while not SHUTDOWN_REQUESTED:
        try:
            processed = process_next_job()
            if not processed:
                time.sleep(poll_interval)
        except Exception as e:
            logger.error("Erreur inattendue dans la boucle du worker : %s", e)
            time.sleep(poll_interval)

    logger.info("HydroPilot Worker arrêté proprement.")


if __name__ == "__main__":
    run_worker_loop()

