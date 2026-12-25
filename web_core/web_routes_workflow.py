"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-25
Objet : Routes du calcul : lancement, comparaison des profils de demande puis calcul détaillé, état, arrêt, historique des travaux ;
        documents joints et bornes de débit. Règles métier : core/lecture_documents.py, core/bornes_metier.py.
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request

from core.bornes_metier import chemin_bornes, enregistrer_bornes, lire_bornes
from core.decision_intelligence import build_workflow_readiness_gate
from core.decision_readiness import evaluate_data_readiness
from core.epanet_patterns import ScenarioInconnu
from core.erreurs_publiques import detail_public
from core.etat_calcul import ecrire_etat, lire_etat
from core.lecture_documents import (
    EXTENSIONS_ADMISES,
    analyser_document,
    appliquer_seuils_du_document,
    dernieres_indications,
    nom_de_fichier_sur,
    pages_du_pdf,
    texte_du_document,
)
from core.modification_debit import ModificationImpossible
from core.profils_demande import CODE_MODELE, DemandeInvalide, profils_a_comparer
from core.tasks.workflow_tasks import lancer_en_arriere_plan
from web_core.config_simulation import construire_config
from web_core.etat_resultats import decrire_resultats
from web_core.garde_simulation import MESSAGE_DEJA_EN_COURS, simulation_en_cours

logger = logging.getLogger(__name__)

bp_workflow = Blueprint('workflow', __name__)


def reglages_comparaison(payload):
    """Codes des profils cochés, qu'ils soient envoyés à plat ou avec les autres réglages."""
    return (payload.get('config_overrides') or payload).get('comparer')


def _refus_calculs_simultanes(project_id):
    """Réponse 429 si la formule n'autorise pas un calcul de plus en même temps, sinon None (comparaison et calcul détaillé)."""
    from sqlalchemy import select

    from core.database import get_db_session
    from core.jobs import clore_jobs_abandonnes
    from core.models import Organization, Project
    from core.quotas import check_concurrent_simulations_quota

    with get_db_session() as session:
        projet = session.execute(select(Project).where((Project.slug == project_id) | (Project.id == project_id))).scalar_one_or_none()
        if projet is None:
            return None
        clore_jobs_abandonnes(session, projet.id)
        permis, message = check_concurrent_simulations_quota(session, session.get(Organization, projet.org_id))
    return None if permis else (jsonify({'success': False, 'error': message, 'quota_exceeded': 'concurrent_simulations'}), 429)


def _register_routes_on(app):
    @app.route('/run_simulation', methods=['POST'])
    def run_simulation():
        """Exécuter la simulation EPANET avec les paramètres"""
        try:
            data = request.get_json()
            project_id = data.get('project_id')
            project_path = f'projects/{project_id}'

            if not Path(project_path).exists():
                return jsonify({'error': 'Projet non trouvé'}), 404
            if simulation_en_cours(project_path):
                return jsonify({'error': MESSAGE_DEJA_EN_COURS, 'deja_en_cours': True}), 409

            def _resolve_inp_path() -> str:
                data_dir_local = Path(project_path) / 'data'
                inp_files = sorted(data_dir_local.glob('*.inp')) if data_dir_local.exists() else []
                if not inp_files:
                    raise FileNotFoundError(f"Aucun fichier .inp trouvé dans {data_dir_local}")
                return str(inp_files[0])

            data_dir = Path(project_path) / 'data'
            inp_candidates = sorted(data_dir.glob('*.inp')) if data_dir.exists() else []
            inp_for_gate = str(inp_candidates[0]) if inp_candidates else None
            readiness = evaluate_data_readiness(project_dir=project_path, inp_path=inp_for_gate)
            readiness_gate = build_workflow_readiness_gate(readiness)
            simulation_mode = 'admissible_decisionnel' if readiness_gate.get('is_decisional') else 'indicatif_non_decisionnel'

            import threading

            payload = dict((data or {}).get('config') or {})
            if not payload:
                payload = dict(data or {})

            inp_path = _resolve_inp_path()
            sim_config = construire_config(payload)
            sim_config, doc_thresholds_applied = appliquer_seuils_du_document(payload, Path(project_path), sim_config)

            arguments = {
                'inp_path': inp_path,
                'scenario': sim_config.get('scenario', 'normal'),
                'config_overrides': sim_config,
                'doc_thresholds_applied': doc_thresholds_applied,
                'simulation_mode': simulation_mode,
                'readiness_gate': readiness_gate,
            }

            # Enregistrement du Job multi-tenant et contrôle des quotas de simultanéité
            par_worker = False
            job_id = None
            quota_error = None
            try:
                from sqlalchemy import select

                from core.database import get_db_session
                from core.jobs import clore_jobs_abandonnes, create_job
                from core.models import Organization, Project
                from core.quotas import check_concurrent_simulations_quota

                with get_db_session() as db_session:
                    proj_db = db_session.execute(
                        select(Project).where((Project.slug == project_id) | (Project.id == project_id))
                    ).scalar_one_or_none()

                    if proj_db:
                        clore_jobs_abandonnes(db_session, proj_db.id)   # la garde a déjà exclu un calcul en cours
                        org_obj = db_session.get(Organization, proj_db.org_id)
                        allowed_sim, err_sim = check_concurrent_simulations_quota(db_session, org_obj)
                        if not allowed_sim:
                            quota_error = err_sim

                    if not quota_error:
                        org_id = proj_db.org_id if proj_db else "default-org"
                        par_worker = bool(proj_db) and current_app.config.get('CALCULS_PAR_WORKER', False)
                        job_obj = create_job(
                            session=db_session,
                            org_id=org_id,
                            project_id=proj_db.id if proj_db else project_id,
                            job_type="simulation",
                            payload={'projet': project_id, **arguments} if par_worker else payload,
                            # « running » : mené ici, dans ce processus ; le worker ne le prend pas.
                            status="pending" if par_worker else "running",
                        )
                        job_id = job_obj.id
            except Exception as je:
                par_worker = False
                print(f"[WARNING] Enregistrement Job DB: {je}")

            if quota_error:
                return jsonify({'error': quota_error, 'quota_exceeded': 'concurrent_simulations'}), 429

            ecrire_etat(project_path, {
                'job_id': job_id,
                'status': 'running',
                'progress': 0,
                'message': 'En attente d\'un calculateur libre…' if par_worker else 'Initialisation...',
                'simulation_mode': simulation_mode,
                'readiness_gate': readiness_gate,
                **({'en_attente': True} if par_worker else {}),
            })

            from core.tasks.simulation_tasks import execute_simulation_task

            def run_simulation_async_task():
                try:
                    execute_simulation_task(
                        job_id=job_id or "job-local",
                        project_id=project_id,
                        **arguments,
                    )
                except Exception as ex:
                    if "Simulation arrêtée" in str(ex):
                        print(f"ℹ️ Simulation interrompue par l'utilisateur: {ex}")
                        return
                    try:
                        with open(f'{project_path}/simulation_status.json', 'r', encoding='utf-8') as rf:
                            cur_data = json.load(rf)
                            if cur_data.get('status') == 'cancelled':
                                return
                    except Exception:
                        pass
                    print(f"❌ Erreur simulation worker: {ex}")
                    detail = detail_public(ex)
                    try:
                        with open(f'{project_path}/simulation_status.json', 'w', encoding='utf-8') as f:
                            json.dump({
                                'job_id': job_id,
                                'status': 'failed',
                                'progress': 0,
                                'message': f"Erreur de calcul: {detail}",
                                'error': detail
                            }, f, ensure_ascii=False, indent=2)
                    except Exception:
                        pass

            if not par_worker:
                threading.Thread(target=run_simulation_async_task, daemon=True).start()

            return jsonify({
                'success': True,
                'job_id': job_id,
                'message': 'Simulation démarrée en arrière-plan',
                'status': 'running',
                'simulation_mode': simulation_mode,
                'readiness': readiness,
                'readiness_gate': readiness_gate,
                'document_thresholds_applied': appliquer_seuils_du_document(payload, Path(project_path), construire_config(payload))[1],
            })

        except (ModificationImpossible, ScenarioInconnu, DemandeInvalide) as e:
            return jsonify({'error': str(e)}), 400
        except Exception as e:
            return jsonify({'error': f'Erreur lors du démarrage: {detail_public(e)}'}), 500

    @app.route('/extract_simulation_document', methods=['POST'])
    def extract_simulation_document():
        try:
            project_id = str(request.form.get('project_id', '')).strip()
            if not project_id:
                return jsonify({'success': False, 'error': 'project_id manquant'}), 400
            if 'document' not in request.files:
                return jsonify({'success': False, 'error': 'Fichier manquant'}), 400

            file_obj = request.files['document']
            if not file_obj or not file_obj.filename:
                return jsonify({'success': False, 'error': 'Nom de fichier invalide'}), 400

            ext = Path(file_obj.filename).suffix.lower()
            if ext not in EXTENSIONS_ADMISES:
                return jsonify({
                    'success': False,
                    'error': f"Format non supporté: {ext}. Formats acceptés: {', '.join(sorted(EXTENSIONS_ADMISES))}",
                }), 400

            project_path = Path('projects') / project_id
            extract_dir = project_path / 'inputs' / 'extracted'
            extract_dir.mkdir(parents=True, exist_ok=True)

            safe_name = nom_de_fichier_sur(file_obj.filename)
            saved_path = extract_dir / safe_name
            file_obj.save(str(saved_path))

            pages = pages_du_pdf(saved_path) if ext == ".pdf" else []
            text = "\n".join([str(p.get("text", "")) for p in pages]) if pages else texte_du_document(saved_path, ext)
            insights = analyser_document(text, pages=pages)
            preview = (text or "").strip()[:5000]

            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
            out_json = extract_dir / f"extraction_{saved_path.stem}_{ts}.json"
            out_payload = {
                "file": saved_path.name,
                "extension": ext,
                "created_at": datetime.now().isoformat(),
                "preview": preview,
                "insights": insights,
            }
            out_json.write_text(json.dumps(out_payload, ensure_ascii=False, indent=2), encoding='utf-8')
            latest_json = extract_dir / "document_insights_latest.json"
            latest_json.write_text(json.dumps(out_payload, ensure_ascii=False, indent=2), encoding='utf-8')

            return jsonify({
                'success': True,
                'file': file_obj.filename,
                'stored_as': safe_name,
                'extraction_json': out_json.name,
                'insights': insights,
                'preview': preview,
                'document_quality': insights.get('data_quality', {}),
            })
        except Exception as e:
            return jsonify({'success': False, 'error': f'Extraction échouée: {detail_public(e)}'}), 500

    @app.route('/get_document_simulation_defaults/<project_id>', methods=['GET'])
    def get_document_simulation_defaults(project_id):
        try:
            project_path = Path("projects") / str(project_id)
            insights = dernieres_indications(project_path)
            thresholds = dict(insights.get("recommended_thresholds", {}) or {})
            flags = dict(insights.get("keyword_flags", {}) or {})
            return jsonify({
                "success": True,
                "recommended_thresholds": thresholds,
                "keyword_flags": flags,
                "data_quality": dict(insights.get("data_quality", {}) or {}),
                "entities_detected": dict(insights.get("entities_detected", {}) or {}),
                "has_document_defaults": bool(thresholds),
                "source": str(project_path / "inputs" / "extracted" / "document_insights_latest.json"),
            })
        except Exception as e:
            return jsonify({"success": False, "error": detail_public(e)}), 500

    @app.route('/get_business_bounds/<project_id>', methods=['GET'])
    def get_business_bounds(project_id):
        try:
            project_path = Path("projects") / str(project_id)
            payload = lire_bornes(project_path)
            return jsonify({"success": True, "bounds": payload})
        except Exception as e:
            return jsonify({"success": False, "error": detail_public(e)}), 500

    @app.route('/save_business_bounds/<project_id>', methods=['POST'])
    def save_business_bounds(project_id):
        try:
            body = request.get_json() or {}
            project_path = Path("projects") / str(project_id)
            payload = dict(body.get("bounds", {}) or {})
            if not payload:
                return jsonify({"success": False, "error": "Payload bounds manquant"}), 400
            enregistrer_bornes(project_path, payload)
            return jsonify({"success": True, "bounds_path": chemin_bornes(project_path).name})
        except Exception as e:
            return jsonify({"success": False, "error": detail_public(e)}), 500

    @app.route('/run_auto_workflow', methods=['POST'])
    def run_auto_workflow():
        """Phase 1 : calcule de 2 à 4 profils de demande et les classe, sans lancer la simulation détaillée."""
        try:
            data = request.get_json() or {}
            project_id = data.get('project_id')
            if not project_id:
                return jsonify({'success': False, 'error': 'project_id manquant'}), 400

            project_path = f'projects/{project_id}'
            if simulation_en_cours(project_path):
                return jsonify({'success': False, 'error': MESSAGE_DEJA_EN_COURS, 'deja_en_cours': True}), 409
            data_dir = Path(project_path) / 'data'
            inp_candidates = sorted(data_dir.glob('*.inp')) if data_dir.exists() else []
            if not inp_candidates:
                return jsonify({'success': False, 'error': 'Aucun fichier .inp trouvé dans le projet'}), 400
            inp_for_gate = str(inp_candidates[0])

            readiness = evaluate_data_readiness(project_dir=project_path, inp_path=inp_for_gate)
            readiness_gate = build_workflow_readiness_gate(readiness)
            simulation_mode = 'admissible_decisionnel' if readiness_gate.get('is_decisional') else 'indicatif_non_decisionnel'

            payload = dict((data or {}).get('config') or {})
            if not payload:
                payload = dict(data or {})

            base_config, _ = appliquer_seuils_du_document(payload, Path(project_path), construire_config(payload))
            profils = profils_a_comparer(project_path, reglages_comparaison(payload))
            base_config.update(scenario=CODE_MODELE.lower(), demande=None)   # chaque calcul reçoit le profil comparé
            etat_commun = {'simulation_mode': simulation_mode, 'readiness_gate': readiness_gate}
            refus = _refus_calculs_simultanes(project_id)
            if refus:
                return refus

            lancer_en_arriere_plan(
                tache='comparaison',
                project_id=project_id,
                arguments={'inp_path': str(inp_candidates[0]), 'base_config': base_config, 'profils': profils, **etat_commun},
                message_initial=f'Initialisation de la comparaison de {len(profils)} profils de demande…',
                etat_commun=etat_commun,
                nb_calculs=len(profils),
            )

            return jsonify({
                'success': True,
                'message': 'Workflow automatique (screening) démarré en arrière-plan',
                'status': 'running',
                'simulation_mode': simulation_mode,
                'readiness': readiness,
                'readiness_gate': readiness_gate,
                'workflow': {
                    'phase': 'screening',
                    'scenarios': [p['code'] for p in profils],
                    'noms': {p['code']: p['nom'] for p in profils},
                    'requires_confirmation': True,
                    'continuation_endpoint': '/run_auto_workflow_continue',
                },
            })

        except (ModificationImpossible, ScenarioInconnu, DemandeInvalide) as e:
            return jsonify({'success': False, 'error': str(e)}), 400
        except Exception as e:
            return jsonify({'success': False, 'error': f'Erreur lors du démarrage workflow auto: {detail_public(e)}'}), 500

    @app.route('/run_auto_workflow_continue', methods=['POST'])
    def run_auto_workflow_continue():
        """Phase 2: lance la simulation détaillée multi-agents après confirmation utilisateur."""
        try:
            data = request.get_json() or {}
            project_id = data.get('project_id')
            if not project_id:
                return jsonify({'success': False, 'error': 'project_id manquant'}), 400

            project_path = f'projects/{project_id}'
            if simulation_en_cours(project_path):
                return jsonify({'success': False, 'error': MESSAGE_DEJA_EN_COURS, 'deja_en_cours': True}), 409
            pending_file = f'{project_path}/workflow_auto_pending.json'
            if not os.path.exists(pending_file):
                return jsonify({'success': False, 'error': "Aucune comparaison de profils n'attend votre choix : relancez-la."}), 400

            with open(pending_file, 'r', encoding='utf-8') as f:
                pending = json.load(f)

            scenarios = [str(x.get('scenario', '')).upper() for x in pending.get('screening_summary') or []]
            scenario_retenu = str(data.get('selected_scenario') or pending.get('worst_scenario') or 'NORMAL').upper()
            if scenario_retenu not in scenarios:
                return jsonify({'success': False, 'error': 'Ce profil ne fait pas partie de la comparaison.'}), 400
            refus = _refus_calculs_simultanes(project_id)
            if refus:
                return refus

            lancer_en_arriere_plan(
                tache='calcul_detaille',
                project_id=project_id,
                arguments={'pending': pending, 'scenario': scenario_retenu},
                message_initial='Initialisation de la simulation détaillée après confirmation...',
                a_supprimer=pending_file,
            )

            return jsonify({
                'success': True,
                'message': 'Simulation détaillée lancée après confirmation',
                'status': 'running',
            })

        except Exception as e:
            return jsonify({'success': False, 'error': f'Erreur lors du lancement détaillé: {detail_public(e)}'}), 500

    @app.route('/simulation_status/<project_id>')
    def simulation_status(project_id):
        """Statut de la simulation et présence de résultats lisibles, même si le dernier calcul a échoué."""
        etat = _lire_etat_simulation(project_id)
        return jsonify({**etat, **decrire_resultats(project_id, etat.get('status', ''))})

    def _lire_etat_simulation(project_id):
        """État enregistré ; un « running » sans signe de vie (DELAI_INACTIVITE_S) est interrompu."""
        try:
            project_path = Path(f'projects/{project_id}')
            status_file = project_path / 'simulation_status.json'

            if status_file.exists():
                status = lire_etat(project_path)
                if not status:
                    return {
                        'status': 'interrupted',
                        'progress': 0,
                        'message': 'État du calcul illisible : relancez la simulation.'
                    }
                if str(status.get('status', '')).lower() == 'running' and not simulation_en_cours(project_path):
                    status = dict(status)
                    status['status'] = 'interrupted'
                    status['message'] = "Calcul interrompu, sans doute par un arrêt ou un redémarrage du serveur. Relancez la simulation."
                return status
            return {'status': 'not_started'}

        except Exception as e:
            return {
                'status': 'interrupted',
                'progress': 0,
                'message': f'Statut temporairement indisponible: {detail_public(e)}'
            }

    @app.route('/stop_simulation/<project_id>', methods=['POST'])
    def stop_simulation(project_id):
        """Arrête la simulation en cours pour un projet."""
        from datetime import datetime, timezone

        from core.jobs import cancel_job

        reason = "Simulation arrêtée par l'utilisateur"
        if request.is_json and request.json:
            reason = request.json.get('reason', reason)

        project_path = Path(f'projects/{project_id}')
        status_file = project_path / 'simulation_status.json'
        job_id = None

        if status_file.exists():
            try:
                with open(status_file, 'r', encoding='utf-8') as f:
                    cur_data = json.load(f)
                    job_id = cur_data.get('job_id')
            except Exception:
                cur_data = {}
        else:
            cur_data = {}

        if job_id:
            try:
                cancel_job(job_id, reason=reason)
            except Exception:
                pass

        cur_data['status'] = 'cancelled'
        cur_data['message'] = reason
        cur_data['error'] = reason
        cur_data['updated_at'] = datetime.now(timezone.utc).isoformat()

        try:
            project_path.mkdir(parents=True, exist_ok=True)
            ecrire_etat(project_path, cur_data)
        except OSError as e:
            logger.warning("Échec écriture status_file pour annulation: %s", e)

        return jsonify({'success': True, 'message': reason, 'status': 'cancelled'})

    @app.route('/api/jobs/<job_id>')
    def api_get_job(job_id):
        """Endpoint JSON retournant l'état d'un job asynchrone."""
        from core.jobs import get_job_info
        info = get_job_info(job_id)
        if not info:
            return jsonify({'error': f'Job {job_id} introuvable'}), 404
        return jsonify({'success': True, 'job': info})

    @app.route('/api/projects/<project_id>/jobs')
    def api_list_project_jobs(project_id):
        """Endpoint JSON listant l'historique des jobs d'un projet."""
        from core.jobs import list_project_jobs
        limit = request.args.get('limit', 10, type=int)
        jobs = list_project_jobs(project_id, limit=limit)
        return jsonify({'success': True, 'project_id': project_id, 'jobs': jobs})

    @app.route('/api/jobs/<job_id>/cancel', methods=['POST'])
    def api_cancel_job(job_id):
        """Endpoint JSON permettant d'annuler un job en cours ou en attente."""
        from core.jobs import cancel_job
        reason = request.json.get('reason', "Annulé par l'utilisateur") if request.is_json else "Annulé par l'utilisateur"
        ok = cancel_job(job_id, reason=reason)
        if not ok:
            return jsonify({'success': False, 'error': f"Impossible d'annuler le job {job_id} (introuvable ou déjà terminé)"}), 400
        return jsonify({'success': True, 'message': f'Job {job_id} annulé avec succès'})

    @app.route('/api/projects/<project_id>/simulations')
    def api_list_project_simulations(project_id):
        """Endpoint JSON listant l'historique des simulations d'un projet."""
        from sqlalchemy import desc, select

        from core.database import get_db_session
        from core.models import Project, Simulation

        limit = request.args.get('limit', 20, type=int)
        with get_db_session() as session:
            sims = session.execute(
                select(Simulation)
                .join(Project, Project.id == Simulation.project_id)
                .where((Project.slug == project_id) | (Project.id == project_id))
                .order_by(desc(Simulation.created_at))
                .limit(limit)
            ).scalars().all()

            sims_data = [
                {
                    'id': s.id,
                    'scenario_name': s.scenario_name,
                    'variant_key': s.variant_key,
                    'status': s.status,
                    'summary_kpis': s.summary_kpis,
                    'execution_time_seconds': s.execution_time_seconds,
                    'created_at': s.created_at.isoformat() if s.created_at else None,
                }
                for s in sims
            ]
            return jsonify({'success': True, 'project_id': project_id, 'simulations': sims_data})


_register_routes_on(bp_workflow)


def register_workflow_routes(app):
    """Enregistre le blueprint du workflow (compatibilité descendante)."""
    if 'workflow' not in app.blueprints:
        app.register_blueprint(bp_workflow)
