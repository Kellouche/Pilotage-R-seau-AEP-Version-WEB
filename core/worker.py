#!/usr/bin/env python3
"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-10-27
Date de modification : 2026-12-25
Objet : Worker d'arrière-plan autonome pour HydroPilot SaaS.
Exécute les simulations EPANET et les tâches lourdes dans un conteneur Linux isolé.
Un travail coupé par un redémarrage est clos « interrompu », jamais relancé sans l'utilisateur.
Conforme à la Roadmap SaaS Phase 4.1 (ADR-0003 & Arbitrage Docker avant Celery lourd).
"""

import gc
import logging
import os
import signal
import time
from datetime import datetime, timedelta, timezone
from functools import partial

from sqlalchemy import select

from core.acces_projet import PROJETS_DEMONSTRATION
from core.database import get_db_session
from core.demonstrations import obtenir_demonstration
from core.identite_processus import identite_courante
from core.avis_fin import avertir_interrompus
from core.jobs import clore_travaux_interrompus
from core.journalisation import configurer
from core.models import Job, Organization
from core.quotas import get_plan_limits
from core.results_manager import RESULTS_CORE_FILE
from core.tasks.simulation_tasks import execute_simulation_task
from core.tasks.workflow_tasks import ETATS_FINAUX, executer_calcul
from web_core.config_simulation import construire_config
from web_core.garde_simulation import simulation_en_cours

configurer(production=(os.environ.get("ENVIRONMENT") or os.environ.get("FLASK_ENV") or "").lower() == "production")
logger = logging.getLogger("hydropilot.worker")

SHUTDOWN_REQUESTED = False


def _signal_handler(signum, frame):
    global SHUTDOWN_REQUESTED
    logger.info("Signal reçu (%s), arrêt ordonné du worker en cours...", signum)
    SHUTDOWN_REQUESTED = True


signal.signal(signal.SIGINT, _signal_handler)
signal.signal(signal.SIGTERM, _signal_handler)


# Ronde de clôture des travaux interrompus : au démarrage, puis à cet intervalle (un travail vivant
# réécrit son signe de vie toutes les 20 s ; un travail coupé est clos au plus tard après le délai d'inactivité).
INTERVALLE_RONDE_S = 60.0


def clore_interrompus() -> None:
    """Clôt les travaux dont le processus a disparu ; ne remet jamais en attente un travail mené ailleurs."""
    try:
        nombre = clore_travaux_interrompus()
        if nombre:
            logger.warning("%d travail(aux) interrompu(s) clos.", nombre)
        avertir_interrompus()
    except Exception as e:
        logger.error("Erreur lors de la clôture des travaux interrompus : %s", e)


# Au-delà de cette attente, un travail passe devant tous les autres, quelle que soit la formule : personne n'attend sans fin.
ATTENTE_MAX_S = 900.0


def choisir_travail(session, maintenant: datetime | None = None) -> str | None:
    """
    Numéro du prochain travail : d'abord celui qui attend depuis trop longtemps, puis la formule la plus élevée
    (docs/15 : « file prioritaire »), puis l'ordre d'arrivée.
    """
    attente = session.execute(
        select(Job.id, Job.created_at, Organization.billing_plan)
        .outerjoin(Organization, Organization.id == Job.org_id).where(Job.status == "pending")
    ).all()
    if not attente:
        return None
    limite = (maintenant or datetime.now(timezone.utc)) - timedelta(seconds=ATTENTE_MAX_S)

    def ordre(ligne) -> tuple:
        cree = ligne.created_at if ligne.created_at.tzinfo else ligne.created_at.replace(tzinfo=timezone.utc)
        if cree <= limite:
            return 0, 0, cree
        return 1, -get_plan_limits(ligne.billing_plan or "")["max_concurrent_simulations"], cree

    return min(attente, key=ordre).id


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
        choisi = choisir_travail(session)
        if not choisi:
            return False
        # Repris sous verrou : un autre worker a pu le prendre entre-temps ; on repasse alors aussitôt.
        job = session.execute(
            select(Job).where(Job.id == choisi, Job.status == "pending").with_for_update(skip_locked=True)
        ).scalar_one_or_none()
        if not job:
            return True

        job.status = "running"
        job.message = "Prise en charge par le worker conteneurisé..."
        job.result_refs = {**(job.result_refs or {}), "proprietaire": identite_courante()}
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
                project_id=payload.get("projet") or project_id,   # nom du dossier, pas le numéro en base
                inp_path=inp_path,
                scenario=scenario,
                config_overrides=config_overrides,
                doc_thresholds_applied=payload.get("doc_thresholds_applied", False),
                simulation_mode=payload.get("simulation_mode"),
                readiness_gate=payload.get("readiness_gate"),
            )
        elif job_type in ETATS_FINAUX:
            options = payload["options"]
            executer_calcul(
                job_id, job_type, payload["projet"], en_base=True,
                etat_final=partial(ETATS_FINAUX[job_type], arguments=options["arguments"]), **options,
            )
        else:
            logger.error("Type de job inconnu : %s pour job_id=%s", job_type, job_id)
            with get_db_session() as session:
                j = session.get(Job, job_id)
                if j:
                    j.status = "failed"
                    j.error_message = f"Type de tâche inconnu : {job_type}"
                    session.commit()
            return True

        logger.info("Job id=%s terminé avec succès.", job_id)

    except Exception as e:
        logger.exception("Échec exécution job_id=%s : %s", job_id, e)
        # La mise à jour de l'échec est déjà gérée par execute_*_task
    finally:
        gc.collect()

    return True


# Réglages d'ouverture de l'atelier : une démonstration se calcule comme le ferait un utilisateur qui ne change rien.
REGLAGES_DEMONSTRATION = {
    "scenario": "NORMAL", "duration": 24, "pumpMode": "Vitesse Variable", "maxRounds": 5,
    "skipPdfReports": True, "skipPressureProfiles": True,
}
_demonstrations_tentees: set[str] = set()


def preparer_demonstration() -> bool:
    """
    Calcule une démonstration livrée sans résultats (image Docker neuve) : elle est en lecture seule, personne d'autre ne
    peut le faire. Une seule tentative par démarrage ; vrai si un calcul a été mené.
    """
    for projet in PROJETS_DEMONSTRATION:
        demo = obtenir_demonstration(projet) if projet not in _demonstrations_tentees else None
        if not demo or (demo["dossier"] / RESULTS_CORE_FILE).exists() or simulation_en_cours(demo["dossier"]):
            continue
        _demonstrations_tentees.add(projet)
        logger.info("Démonstration sans résultats, calcul lancé : %s", projet)
        try:
            execute_simulation_task(
                job_id=f"demonstration-{projet}", project_id=projet, inp_path=str(demo["chemin_modele"]), scenario="normal",
                config_overrides=construire_config(REGLAGES_DEMONSTRATION), simulation_mode="indicatif_non_decisionnel",
            )
        except Exception:
            logger.exception("Démonstration %s non calculée", projet)
        return True
    return False


def run_worker_loop():
    """Boucle principale d'écoute et de traitement des tâches."""
    poll_interval = float(os.environ.get("WORKER_POLL_INTERVAL", "2.0"))
    logger.info("=== Démarrage HydroPilot Worker (PID %d, intervalle %.1fs) ===", os.getpid(), poll_interval)

    clore_interrompus()
    derniere_ronde = time.monotonic()

    while not SHUTDOWN_REQUESTED:
        if time.monotonic() - derniere_ronde >= INTERVALLE_RONDE_S:
            clore_interrompus()
            derniere_ronde = time.monotonic()
        try:
            processed = process_next_job()
            if not processed and not preparer_demonstration():   # jamais avant le calcul d'un utilisateur
                time.sleep(poll_interval)
        except Exception as e:
            logger.error("Erreur inattendue dans la boucle du worker : %s", e)
            time.sleep(poll_interval)

    logger.info("HydroPilot Worker arrêté proprement.")


if __name__ == "__main__":
    run_worker_loop()

