"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-25
Objet : Exécution asynchrone découplée des simulations EPANET (ADR 0003). La simulation simple tourne dans son propre processus (core/processus_epanet.py) ;
        comparaison des scénarios et calcul détaillé : core/tasks/workflow_tasks.py.
        À la fin, seul le début du fichier de résultats est relu (synthèse) : le relire en entier (plus de
        100 Mo sur un gros réseau) bloquait les autres requêtes du serveur pendant plusieurs secondes.
"""

import gc
import logging
from pathlib import Path
from typing import Optional, Dict, Any

from core.avis_fin import avertir_fin
from core.jobs import calcul_annule, update_job_progress
from core.journalisation import suivre_travail
from core.processus_epanet import CalculAnnule, ErreurTache, executer_suivi
from core.publication_resultats import publier_annexes, publier_resultats
from core.results_manager import load_results_summary

logger = logging.getLogger("hydropilot.tasks")


@suivre_travail
def execute_simulation_task(
    job_id: str,
    project_id: str,
    inp_path: str,
    scenario: str = "normal",
    config_overrides: Optional[Dict[str, Any]] = None,
    doc_thresholds_applied: bool = False,
    simulation_mode: Optional[str] = None,
    readiness_gate: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Exécute la simulation web hydraulique de façon isolée et met à jour le Job et simulation_status.json.
    """
    project_path = Path(f"projects/{project_id}")

    try:
        update_job_progress(
            job_id=job_id,
            progress=5,
            message="Initialisation des paramètres...",
            status="running",
            project_slug=project_id,
        )

        def sur_progression(progress: int, message: str):
            # Seule la relecture des résultats, plus bas, autorise 100 % et l'état « completed ».
            update_job_progress(
                job_id=job_id,
                progress=max(5, min(99, int(progress))),
                message=message,
                status="running",
                project_slug=project_id,
            )

        executer_suivi(
            "simulation",
            {
                "project_id": project_id,
                "inp_path": str(inp_path),
                "scenario": scenario,
                "config_overrides": config_overrides or {},
            },
            sur_progression=sur_progression,
            annule=lambda: calcul_annule(job_id, project_id),
        )
        if calcul_annule(job_id, project_id):
            raise CalculAnnule("Calcul arrêté à la demande.")

        # Publiés avant l'annonce de la fin : la page ouvre alors ce calcul, jamais le précédent.
        publier_resultats(project_id, project_path)
        # Contrôle de lecture et synthèse (23 indicateurs de « summary ») lus au début du fichier seulement.
        synthese = load_results_summary(project_path)

        summary_kpis = {
            "execution_status": "success",
            "scenario": scenario,
            "doc_thresholds_applied": doc_thresholds_applied,
            "simulation_mode": simulation_mode,
            "readiness_gate": readiness_gate,
            "kpis_summary": synthese.get("summary") or {},
        }

        update_job_progress(
            job_id=job_id,
            progress=100,
            message="Simulation terminée avec succès !",
            status="completed",
            result_payload=summary_kpis,
            project_slug=project_id,
        )

        avertir_fin(project_id, job_id, 'termine')
        publier_annexes(project_id, project_path)

        # Enregistrement dans l'historique des simulations de la base multi-tenant
        try:
            from sqlalchemy import select
            from core.database import get_db_session
            from core.models import Simulation, Project
            with get_db_session() as db_session:
                proj = db_session.execute(
                    select(Project).where((Project.slug == project_id) | (Project.id == project_id))
                ).scalar_one_or_none()
                if proj and proj.org_id:
                    sim_record = Simulation(
                        project_id=proj.id,
                        scenario_name=scenario or "normal",
                        status="completed",
                        results_core_key=f"{proj.org_id}/{project_id}/results_core.json",
                        summary_kpis=summary_kpis.get("kpis_summary", {}),
                    )
                    db_session.add(sim_record)
                    db_session.commit()
                    logger.info("Simulation enregistrée en base et synchronisée ArtifactStore (id=%s, projet=%s)", sim_record.id, proj.slug)
                elif proj:
                    sim_record = Simulation(
                        project_id=proj.id,
                        scenario_name=scenario or "normal",
                        status="completed",
                        summary_kpis=summary_kpis.get("kpis_summary", {}),
                    )
                    db_session.add(sim_record)
                    db_session.commit()
                    logger.info("Simulation enregistrée en base (id=%s, projet=%s)", sim_record.id, proj.slug)
        except Exception as se:
            logger.warning("Enregistrement Simulation DB non bloquant : %s", se)

        logger.info("Simulation terminée pour job_id=%s (projet=%s)", job_id, project_id)
        return summary_kpis

    except CalculAnnule:
        logger.info("Simulation arrêtée par l'utilisateur (job=%s)", job_id)
        # Aligne l'état du projet quand l'arrêt est passé par le travail seul ; « cancelled » reste acquis.
        update_job_progress(job_id=job_id, status="cancelled", project_slug=project_id)
        avertir_fin(project_id, job_id, None)
        return {"execution_status": "cancelled", "message": "Simulation arrêtée par l'utilisateur"}
    except Exception as e:
        logger.exception("Échec lors de l'exécution de la simulation (job=%s) : %s", job_id, e)
        detail = (e.message_erreur if isinstance(e, ErreurTache) else str(e))[:300]
        update_job_progress(
            job_id=job_id,
            progress=0,
            message=f"Erreur de simulation : {detail}",
            status="failed",
            error_message=detail,
            project_slug=project_id,
        )
        avertir_fin(project_id, job_id, 'echec')
        raise
    finally:
        gc.collect()
