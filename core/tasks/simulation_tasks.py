"""
Module core.tasks.simulation_tasks : Exécution asynchrone découplée des simulations EPANET
et des workflows d'optimisation HydroPilot.
Conforme à ADR-0003 et Phase 2.2 de la Roadmap SaaS.
"""

import gc
import json
import logging
from pathlib import Path
from typing import Optional, Dict, Any

from core.jobs import update_job_progress
from core.results_manager import load_results

logger = logging.getLogger("hydropilot.tasks")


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

        from web_core.web_simulation_pipeline import set_progress_callback, run_web_simulation

        def progress_callback(progress: int, message: str):
            # Vérifier si la simulation a été interrompue/annulée
            try:
                status_path = Path(f"projects/{project_id}/simulation_status.json")
                if status_path.exists():
                    with open(status_path, "r", encoding="utf-8") as sf:
                        cur_status = json.load(sf)
                        if cur_status.get("status") == "cancelled":
                            raise RuntimeError("Simulation arrêtée par l'utilisateur")
            except RuntimeError:
                raise
            except Exception:
                pass

            update_job_progress(
                job_id=job_id,
                progress=progress,
                message=message,
                status="completed" if progress >= 100 else "running",
                project_slug=project_id,
            )

        set_progress_callback(progress_callback)

        update_job_progress(
            job_id=job_id,
            progress=15,
            message="Exécution du calcul hydraulique EPANET...",
            status="running",
            project_slug=project_id,
        )

        # Lancement du moteur de simulation
        results = run_web_simulation(
            project_id=project_id,
            inp_path=inp_path,
            scenario=scenario,
            config_overrides=config_overrides or {},
        )

        # Relecture sécurisée des résultats
        # Essayer ArtifactStore si org_id disponible dans le job
        try:
            from core.jobs import get_job
            job = get_job(job_id)
            if job and job.org_id:
                from core.results_manager_saas import get_results_manager_saas
                results_manager = get_results_manager_saas()
                try:
                    results_core = results_manager.load_results(
                        org_id=str(job.org_id),
                        project_id=project_id,
                        load_export=False,
                    )
                except Exception:
                    # Fallback vers filesystem
                    results_core = load_results(project_path, load_export=False)
            else:
                results_core = load_results(project_path, load_export=False)
        except Exception:
            # Fallback vers filesystem
            results_core = load_results(project_path, load_export=False)

        summary_kpis = {
            "execution_status": "success",
            "scenario": scenario,
            "doc_thresholds_applied": doc_thresholds_applied,
            "simulation_mode": simulation_mode,
            "readiness_gate": readiness_gate,
            "kpis_summary": results_core.get("kpis", {}) if isinstance(results_core, dict) else {},
        }

        update_job_progress(
            job_id=job_id,
            progress=100,
            message="Simulation terminée avec succès !",
            status="completed",
            result_payload=summary_kpis,
            project_slug=project_id,
        )

        # Enregistrement dans l'historique des simulations de la base multi-tenant et ArtifactStore
        try:
            from sqlalchemy import select
            from core.database import get_db_session
            from core.models import Simulation, Project
            with get_db_session() as db_session:
                proj = db_session.execute(
                    select(Project).where((Project.slug == project_id) | (Project.id == project_id))
                ).scalar_one_or_none()
                if proj and proj.org_id:
                    # Bascule SaaS vers ArtifactStore
                    from core.results_manager_saas import get_results_manager_saas
                    from core.project_manager_saas import get_project_manager_saas

                    res_mgr = get_results_manager_saas()
                    prj_mgr = get_project_manager_saas()

                    # 1. Enregistrement des résultats splités dans ArtifactStore
                    if isinstance(results, dict) and results:
                        try:
                            res_mgr.write_split_results(
                                org_id=str(proj.org_id),
                                project_id=project_id,
                                results=results,
                                write_export=True,
                            )
                        except Exception as wre:
                            logger.warning("Écriture split results dans ArtifactStore échouée : %s", wre)

                    # 2. Synchronisation de tous les artefacts d'outputs vers ArtifactStore
                    outputs_dir = project_path / "outputs"
                    if outputs_dir.exists():
                        try:
                            prj_mgr.sync_local_directory_to_storage(
                                org_id=str(proj.org_id),
                                project_id=project_id,
                                local_dir=outputs_dir,
                                target_prefix="outputs",
                            )
                        except Exception as synce:
                            logger.warning("Synchronisation outputs vers ArtifactStore échouée : %s", synce)

                    # 3. Synchronisation du fichier de statut
                    status_path = project_path / "simulation_status.json"
                    if status_path.exists():
                        try:
                            prj_mgr.put_project_artifact(
                                org_id=str(proj.org_id),
                                project_id=project_id,
                                artifact_path="simulation_status.json",
                                data=status_path.read_bytes(),
                                content_type="application/json",
                            )
                        except Exception as ste:
                            logger.warning("Synchronisation simulation_status vers ArtifactStore échouée : %s", ste)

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

    except Exception as e:
        if "Simulation arrêtée" in str(e):
            logger.info("Simulation arrêtée par l'utilisateur (job=%s)", job_id)
            return {"execution_status": "cancelled", "message": "Simulation arrêtée par l'utilisateur"}
        logger.exception("Échec lors de l'exécution de la simulation (job=%s) : %s", job_id, e)
        update_job_progress(
            job_id=job_id,
            progress=0,
            message=f"Erreur de simulation : {str(e)}",
            status="failed",
            error_message=str(e),
            project_slug=project_id,
        )
        raise
    finally:
        gc.collect()


def execute_auto_workflow_task(
    job_id: str,
    project_id: str,
    inp_path: str,
    scenario: str = "normal",
    config_overrides: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Exécute le workflow automatisé de simulation, analyse et optimisation.
    """
    try:
        update_job_progress(
            job_id=job_id,
            progress=5,
            message="Démarrage du workflow automatisé...",
            status="running",
            project_slug=project_id,
        )

        from web_core.web_simulation_pipeline import set_progress_callback, run_auto_workflow

        def progress_callback(progress: int, message: str):
            # Vérifier si la simulation a été interrompue/annulée
            try:
                status_path = Path(f"projects/{project_id}/simulation_status.json")
                if status_path.exists():
                    with open(status_path, "r", encoding="utf-8") as sf:
                        cur_status = json.load(sf)
                        if cur_status.get("status") == "cancelled":
                            raise RuntimeError("Simulation arrêtée par l'utilisateur")
            except RuntimeError:
                raise
            except Exception:
                pass

            update_job_progress(
                job_id=job_id,
                progress=progress,
                message=message,
                status="completed" if progress >= 100 else "running",
                project_slug=project_id,
            )

        set_progress_callback(progress_callback)

        res = run_auto_workflow(
            project_id=project_id,
            inp_path=inp_path,
            scenario=scenario,
            config_overrides=config_overrides or {},
        )

        update_job_progress(
            job_id=job_id,
            progress=100,
            message="Workflow automatisé finalisé !",
            status="completed",
            result_payload=res if isinstance(res, dict) else {},
            project_slug=project_id,
        )
        return res if isinstance(res, dict) else {}

    except Exception as e:
        logger.exception("Échec du workflow auto (job=%s) : %s", job_id, e)
        update_job_progress(
            job_id=job_id,
            progress=0,
            message=f"Erreur workflow auto : {str(e)}",
            status="failed",
            error_message=str(e),
            project_slug=project_id,
        )
        raise
    finally:
        gc.collect()


def execute_detailed_analysis_task(
    job_id: str,
    project_id: str,
    inp_path: str,
    scenario: str = "normal",
    config_overrides: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Exécute l'analyse hydraulique détaillée avec génération de profils et exports haute résolution.
    """
    try:
        update_job_progress(
            job_id=job_id,
            progress=5,
            message="Démarrage de l'analyse détaillée...",
            status="running",
            project_slug=project_id,
        )

        from web_core.web_simulation_pipeline import set_progress_callback, run_detailed_analysis

        def progress_callback(progress: int, message: str):
            # Vérifier si la simulation a été interrompue/annulée
            try:
                status_path = Path(f"projects/{project_id}/simulation_status.json")
                if status_path.exists():
                    with open(status_path, "r", encoding="utf-8") as sf:
                        cur_status = json.load(sf)
                        if cur_status.get("status") == "cancelled":
                            raise RuntimeError("Simulation arrêtée par l'utilisateur")
            except RuntimeError:
                raise
            except Exception:
                pass

            update_job_progress(
                job_id=job_id,
                progress=progress,
                message=message,
                status="completed" if progress >= 100 else "running",
                project_slug=project_id,
            )

        set_progress_callback(progress_callback)

        res = run_detailed_analysis(
            project_id=project_id,
            inp_path=inp_path,
            scenario=scenario,
            config_overrides=config_overrides or {},
        )

        update_job_progress(
            job_id=job_id,
            progress=100,
            message="Analyse détaillée terminée avec succès !",
            status="completed",
            result_payload=res if isinstance(res, dict) else {},
            project_slug=project_id,
        )
        return res if isinstance(res, dict) else {}

    except Exception as e:
        logger.exception("Échec de l'analyse détaillée (job=%s) : %s", job_id, e)
        update_job_progress(
            job_id=job_id,
            progress=0,
            message=f"Erreur analyse détaillée : {str(e)}",
            status="failed",
            error_message=str(e),
            project_slug=project_id,
        )
        raise
    finally:
        gc.collect()
