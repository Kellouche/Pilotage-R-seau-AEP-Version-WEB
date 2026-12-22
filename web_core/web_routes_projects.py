#!/usr/bin/env python3
"""
Routes Flask pour la gestion des projets HydroPilot (Blueprint).
"""

from datetime import datetime
from pathlib import Path
import json
import logging
import os
import shutil

from flask import Blueprint, current_app, jsonify, render_template, request, redirect, url_for
from flask_login import current_user

logger = logging.getLogger(__name__)

from core.project_manager import create_project
from core.results_manager import load_results, ResultsNotFoundError
from core.project_manager_saas import get_project_manager_saas
from core.results_manager_saas import get_results_manager_saas
from core.auth_decorators import require_auth

bp_projects = Blueprint('projects', __name__)


from werkzeug.utils import secure_filename
from sqlalchemy import select, delete
from core.inp_parser import parse_inp_file
from core.auth_decorators import resolve_actor, require_project_access
from core.database import get_db_session
from core.models import Project, Organization

@bp_projects.route('/upload', methods=['POST'])
def upload_file():
    """Upload et création d'un projet avec carte réseau initiale."""
    if 'file' not in request.files:
        return jsonify({'error': 'Aucun fichier sélectionné'}), 400

    file = request.files['file']
    if not file or not file.filename:
        return jsonify({'error': 'Aucun fichier sélectionné'}), 400

    orig_filename = file.filename
    clean_filename = secure_filename(orig_filename)
    if not clean_filename.lower().endswith('.inp'):
        return jsonify({'error': 'Format invalide. Seuls les fichiers de modélisation EPANET (.inp) sont acceptés.'}), 400

    raw_project_name = request.form.get('project_name', '').strip() or Path(clean_filename).stem
    upload_folder = current_app.config.get('UPLOAD_FOLDER', 'uploads')
    temp_path = os.path.join(upload_folder, clean_filename)

    try:
        file.save(temp_path)

        # Validation de syntaxe EPANET (.inp)
        try:
            nodes, links, coords = parse_inp_file(temp_path)
            if not nodes and not links:
                return jsonify({'error': 'Le fichier .inp ne contient aucun composant réseau valide (nœuds/conduites).'}), 400
        except Exception as pe:
            return jsonify({'error': f'Le fichier .inp est invalide ou corrompu : {str(pe)}'}), 400

        actor, org, role = resolve_actor()

        # Contrôle des quotas selon le plan d'abonnement (Fiche Produit & ADR-0005)
        from core.quotas import check_network_size_quota, check_projects_count_quota

        # 1. Vérification de la taille du réseau (.inp)
        allowed_nodes, err_nodes = check_network_size_quota(org, len(nodes))
        if not allowed_nodes:
            return jsonify({'error': err_nodes, 'quota_exceeded': 'network_size'}), 403

        # 2. Vérification du quota de projets de l'organisation
        with get_db_session() as quota_session:
            allowed_proj, err_proj = check_projects_count_quota(quota_session, org)
            if not allowed_proj:
                return jsonify({'error': err_proj, 'quota_exceeded': 'max_projects'}), 403

        # Utiliser le gestionnaire SaaS avec ArtifactStore
        project_manager = get_project_manager_saas()
        # Générer un slug sécurisé à partir du nom du projet
        from core.project_manager import _safe_project_name
        project_id = _safe_project_name(raw_project_name)

        # Créer le projet avec ArtifactStore
        target_org_id = org.id if org else None
        if not target_org_id:
            with get_db_session() as session:
                default_org = session.execute(select(Organization).limit(1)).scalar_one_or_none()
                if default_org:
                    target_org_id = default_org.id

        if target_org_id:
            # Vérifier si le projet existe déjà
            with get_db_session() as session:
                existing = session.execute(
                    select(Project).where((Project.id == project_id) | (Project.slug == project_id))
                ).scalar_one_or_none()
                if existing:
                    if org:
                        return jsonify({'error': 'Un projet avec cet identifiant existe déjà'}), 409
                    else:
                        session.delete(existing)
                        session.commit()

            # Créer dans ArtifactStore
            try:
                project_manager.create_project(
                    org_id=str(target_org_id),
                    project_id=project_id,
                    project_name=raw_project_name,
                    inp_source_path=Path(temp_path),
                    nodes_count=len(nodes) if 'nodes' in locals() else 0,
                    pipes_count=len(links) if 'links' in locals() else 0,
                )
            except Exception as e:
                return jsonify({'error': f'Erreur lors de la création du projet: {str(e)}'}), 500

            # Double écriture temporaire pour rétro-compatibilité (Phase 1)
            # À supprimer une fois toutes les routes migrées vers ArtifactStore
            try:
                project_dir = create_project(raw_project_name, temp_path)
            except Exception as e:
                logger.warning(f"Double écriture filesystem échouée (non bloquant): {e}")

            # Enregistrrement en base de données
            with get_db_session() as session:
                db_proj = Project(
                    id=project_id,
                    name=raw_project_name,
                    slug=project_id,
                    org_id=target_org_id,
                    created_by_id=getattr(actor, 'id', None) if actor else None,
                    source_inp_key=f"{target_org_id}/{project_id}/data/{clean_filename}",
                    nodes_count=len(nodes) if 'nodes' in locals() else 0,
                    pipes_count=len(links) if 'links' in locals() else 0,
                )
                session.add(db_proj)
                session.commit()
        else:
            # Fallback rétro-compatible pour développement local
            project_dir = create_project(raw_project_name, temp_path)
            project_id = project_dir.name

        return jsonify({
            'success': True,
            'project_id': project_id,
            'project_name': raw_project_name,
            'filename': clean_filename,
            'nodes_count': len(nodes),
            'links_count': len(links),
        })
    except FileExistsError as e:
        return jsonify({'error': str(e)}), 409
    except Exception as e:
        return jsonify({'error': f'Erreur lors de la création du projet: {str(e)}'}), 500
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass


def _fetch_projects_for_actor():
    """Récupère les projets filtrés pour l'organisation de l'acteur courant."""
    actor, org, role = resolve_actor()
    projects = []
    projects_dir = 'projects'

    if org:
        with get_db_session() as session:
            db_projects = session.execute(
                select(Project).where(Project.org_id == org.id).order_by(Project.created_at.desc())
            ).scalars().all()

            results_manager = get_results_manager_saas()

            for p in db_projects:
                project_id = p.slug or p.id
                status = getattr(p, 'status', 'NEW') or 'NEW'
                date = p.created_at.strftime('%Y-%m-%d %H:%M:%S') if p.created_at else ''

                # Essayer de charger les résultats depuis ArtifactStore
                try:
                    results = results_manager.load_results(
                        org_id=str(org.id),
                        project_id=project_id,
                        load_export=False,
                    )
                    status = results.get('summary', {}).get('overall_status', status)
                    date = results.get('project_info', {}).get('timestamp', date)
                except ResultsNotFoundError:
                    # Fallback: essayer le filesystem local
                    project_path = os.path.join(projects_dir, project_id)
                    if os.path.exists(project_path):
                        try:
                            results = load_results(Path(project_path), load_export=False)
                            status = results.get('summary', {}).get('overall_status', status)
                            date = results.get('project_info', {}).get('timestamp', date)
                        except ResultsNotFoundError:
                            pass

                projects.append({
                    'id': project_id,
                    'name': p.name,
                    'date': date,
                    'status': status,
                    'nodes_count': p.nodes_count,
                    'pipes_count': p.pipes_count,
                })
    else:
        # Fallback rétro-compatible pour le développement local non partitionné
        if os.path.exists(projects_dir):
            for project_id in os.listdir(projects_dir):
                project_path = os.path.join(projects_dir, project_id)
                if os.path.isdir(project_path):
                    data_dir = os.path.join(project_path, 'data')
                    if os.path.exists(data_dir):
                        inp_files = [f for f in os.listdir(data_dir) if f.endswith('.inp')]
                        if inp_files:
                            project_name = inp_files[0].replace('.inp', '').replace('_', ' ')
                            status = 'NEW'
                            date = ''
                            try:
                                results = load_results(Path(project_path), load_export=False)
                                status = results.get('summary', {}).get('overall_status', 'OK')
                                date = results.get('project_info', {}).get('timestamp', '')
                            except ResultsNotFoundError:
                                pass
                            projects.append({
                                'id': project_id,
                                'name': project_name,
                                'date': date,
                                'status': status
                            })

    projects.sort(key=lambda x: str(x.get('date', '')), reverse=True)
    return projects, org, role


@bp_projects.route('/delete_project/<project_id>', methods=['DELETE'])
@require_project_access(min_role="engineer")
def delete_project(project_id):
    """Supprime un projet et tous ses fichiers."""
    try:
        actor, org, role = resolve_actor()

        # Libérer les handles de fichiers EPANET / epyt ouverts
        import gc
        gc.collect()

        # Suppression depuis ArtifactStore si organisation présente
        if org:
            project_manager = get_project_manager_saas()
            deleted = project_manager.delete_project(org_id=str(org.id), project_id=project_id)

            if not deleted:
                # Fallback: essayer de supprimer depuis le filesystem local
                project_path = f'projects/{project_id}'
                if os.path.exists(project_path):
                    def _remove_readonly(func, path, excinfo):
                        import time
                        time.sleep(0.05)
                        try:
                            os.chmod(path, 0o777)
                            func(path)
                        except Exception:
                            pass

                    try:
                        shutil.rmtree(project_path, onexc=_remove_readonly)
                    except TypeError:
                        shutil.rmtree(project_path, onerror=_remove_readonly)
                    except Exception:
                        shutil.rmtree(project_path, ignore_errors=True)
        else:
            # Fallback rétro-compatible pour développement local
            project_path = f'projects/{project_id}'
            if not os.path.exists(project_path):
                return jsonify({'success': False, 'error': 'Projet non trouvé'}), 404

            def _remove_readonly(func, path, excinfo):
                import time
                time.sleep(0.05)
                try:
                    os.chmod(path, 0o777)
                    func(path)
                except Exception:
                    pass

            try:
                shutil.rmtree(project_path, onexc=_remove_readonly)
            except TypeError:
                shutil.rmtree(project_path, onerror=_remove_readonly)
            except Exception:
                shutil.rmtree(project_path, ignore_errors=True)

        # Suppression cohérente en base de données
        with get_db_session() as session:
            session.execute(
                delete(Project).where((Project.id == project_id) | (Project.slug == project_id))
            )
            session.commit()

        return jsonify({
            'success': True,
            'message': f'Projet {project_id} supprimé avec succès'
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Erreur lors de la suppression: {str(e)}'
        }), 500


@bp_projects.route('/projects')
def list_projects():
    """Liste tous les projets analysés pour l'organisation active."""
    if current_user.is_authenticated and getattr(current_user, "is_superadmin", False):
        return redirect(url_for("admin.list_subscribers"))

    projects, org, role = _fetch_projects_for_actor()
    return render_template('projects.html', projects=projects, current_org=org, current_role=role)


@bp_projects.route('/projects_list')
def projects_list():
    """Retourne la liste des projets (JSON) pour l'organisation active."""
    projects, _, _ = _fetch_projects_for_actor()
    return jsonify({'projects': projects})


@bp_projects.route('/load_project/<project_id>')
@require_project_access(min_role="viewer")
def load_project(project_id):
    """Charge un projet existant."""
    actor, org, role = resolve_actor()

    try:
        # Essayer ArtifactStore si organisation présente
        if org:
            results_manager = get_results_manager_saas()
            try:
                results = results_manager.load_results(
                    org_id=str(org.id),
                    project_id=project_id,
                    load_export=True,
                )
                return jsonify({'success': True, 'results': results})
            except ResultsNotFoundError:
                # Fallback vers filesystem local
                pass

        # Fallback rétro-compatible filesystem
        project_path = f'projects/{project_id}'
        if not os.path.exists(project_path):
            return jsonify({'error': 'Projet non trouvé'}), 404

        results = load_results(Path(project_path), load_export=True)
        return jsonify({'success': True, 'results': results})
    except Exception as e:
        return jsonify({'error': f'Erreur lors du chargement: {str(e)}'}), 500


def _workflow_auto_du_projet(project_path: Path):
    """Métadonnées de comparaison survivantes : fichier stable, sinon dernier rapport de screening."""
    try:
        stable = project_path / 'outputs' / 'workflow_auto.json'
        if stable.exists():
            return json.loads(stable.read_text(encoding='utf-8'))
        rapports = project_path / 'reports' / 'rapports'
        if rapports.is_dir():
            fichiers = sorted(rapports.glob('workflow_auto_screening_*.json'), key=lambda p: p.stat().st_mtime, reverse=True)
            if fichiers:
                payload = json.loads(fichiers[0].read_text(encoding='utf-8'))
                return payload.get('workflow_auto') or None
    except (OSError, ValueError):
        return None
    return None


def _completer_workflow_auto(results: dict, project_id: str) -> dict:
    """Rétablit la comparaison si une simulation ultérieure a écrasé les métadonnées racines."""
    if (results.get('workflow_auto') or {}).get('phase'):
        return results
    workflow = _workflow_auto_du_projet(Path('projects') / project_id)
    if workflow:
        workflow = dict(workflow)
        workflow['_restitue'] = True
        results['workflow_auto'] = workflow
    return results


@bp_projects.route('/get_project_results/<project_id>')
@require_project_access(min_role="viewer")
def get_project_results(project_id):
    """Retourne les résultats complets d'un projet, ou d'un scénario donné (?scenario=POINTE)."""
    scenario = str(request.args.get('scenario') or '').strip().upper()
    if scenario:
        if len(scenario) > 30 or not all(c.isalnum() or c in '_-' for c in scenario):
            return jsonify({'error': 'Scénario invalide'}), 400
        dossier = Path('projects') / project_id / 'outputs' / 'scenarios' / scenario
        if not dossier.exists():
            return jsonify({'error': 'Scénario non trouvé'}), 404
        try:
            results = load_results(dossier, load_export=True)
        except ResultsNotFoundError:
            return jsonify({'error': 'Résultats du scénario non trouvés'}), 404
        # La comparaison et ses métadonnées décrivent l'ensemble des scénarios, pas la série choisie.
        try:
            racine = load_results(Path('projects') / project_id, load_export=False)
            workflow = racine.get('workflow_auto')
            if not (workflow or {}).get('phase'):
                workflow = _workflow_auto_du_projet(Path('projects') / project_id)
            if workflow:
                results['workflow_auto'] = workflow
            if racine.get('params_used') and not results.get('params_used'):
                results['params_used'] = racine['params_used']
        except ResultsNotFoundError:
            pass
        return jsonify(results)
    try:
        actor, org, role = resolve_actor()

        # Essayer ArtifactStore si organisation présente
        if org:
            results_manager = get_results_manager_saas()
            try:
                results = results_manager.load_results(
                    org_id=str(org.id),
                    project_id=project_id,
                    load_export=True,
                )
                return jsonify(_completer_workflow_auto(results, project_id))
            except ResultsNotFoundError:
                # Fallback vers filesystem local
                pass

        # Fallback rétro-compatible filesystem
        project_path = Path(f'projects/{project_id}')
        try:
            results = load_results(project_path, load_export=True)
        except ResultsNotFoundError:
            return jsonify({'error': 'Résultats non trouvés'}), 404

        return jsonify(_completer_workflow_auto(results, project_id))

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@bp_projects.route('/save_scenario/<project_id>', methods=['POST'])
@require_project_access(min_role="engineer")
def save_scenario(project_id):
    """Sauvegarde un scénario de simulation."""
    try:
        actor, org, role = resolve_actor()
        data = request.get_json()

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        scenario_name = (
            str(data.get('scenario_name') or data.get('name') or f'scenario_{timestamp}')
            .strip()
            .replace('/', '_')
            .replace('\\', '_')
        )

        config_keys = [
            'pressureMin', 'pressureMax', 'velocityMin', 'velocityMax',
            'consigneStart', 'maxRounds', 'timeStep', 'etatStart', 'pumpMode',
            'seuilRecurrencePression', 'seuilRecurrenceEnergie', 'seuilRecurrenceVitesse',
            'seuilListingNonConformites', 'comparatifScope', 'skipCourbes',
            'skipAuditHydraulique', 'consoleCompact', 'selectedProfile', 'selectedScenario',
            'timeVariation', 'scenario', 'genererGraphiquesHauteResolution',
            'skipPdfReports', 'skipPressureProfiles'
        ]
        config = {}
        for k in config_keys:
            if k in data:
                config[k] = data.get(k)

        payload = {
            'name': str(data.get('name') or scenario_name),
            'description': str(data.get('description') or '').strip(),
            'created_at': datetime.now().isoformat(),
            'type': 'custom_user_scenario',
            'config': config,
        }

        # Stocker dans ArtifactStore si organisation présente
        if org:
            project_manager = get_project_manager_saas()
            scenario_key = f"scenarios/{scenario_name}.json"
            try:
                project_manager.put_project_artifact(
                    org_id=str(org.id),
                    project_id=project_id,
                    artifact_path=scenario_key,
                    data=json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8"),
                    content_type="application/json",
                )
            except Exception as e:
                logger.warning(f"Stockage ArtifactStore échoué (fallback filesystem): {e}")
                # Fallback vers filesystem
                scenarios_dir = f'projects/{project_id}/scenarios'
                os.makedirs(scenarios_dir, exist_ok=True)
                scenario_path = f'{scenarios_dir}/{scenario_name}.json'
                with open(scenario_path, 'w', encoding='utf-8') as f:
                    json.dump(payload, f, indent=2, ensure_ascii=False)
        else:
            # Fallback rétro-compatible filesystem
            scenarios_dir = f'projects/{project_id}/scenarios'
            os.makedirs(scenarios_dir, exist_ok=True)
            scenario_path = f'{scenarios_dir}/{scenario_name}.json'
            with open(scenario_path, 'w', encoding='utf-8') as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)

        return jsonify({
            'success': True,
            'scenario_name': scenario_name,
            'message': f'Scénario "{scenario_name}" sauvegardé avec succès'
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        })


@bp_projects.route('/list_scenarios/<project_id>', methods=['GET'])
def list_scenarios(project_id):
    """Liste tous les scénarios disponibles pour un projet."""
    try:
        actor, org, role = resolve_actor()
        scenarios = []

        # Essayer ArtifactStore si organisation présente
        if org:
            project_manager = get_project_manager_saas()
            try:
                scenario_keys = project_manager.list_project_artifacts(
                    org_id=str(org.id),
                    project_id=project_id,
                    prefix="scenarios/",
                )
                for key in scenario_keys:
                    if key.endswith('.json'):
                        try:
                            data_bytes = project_manager.get_project_artifact(
                                org_id=str(org.id),
                                project_id=project_id,
                                artifact_path=key,
                            )
                            scenario_data = json.loads(data_bytes.decode("utf-8"))
                            if isinstance(scenario_data, dict) and 'config' in scenario_data:
                                scenario_name = str(scenario_data.get('name') or key[:-5])
                                scenario_config = dict(scenario_data.get('config', {}) or {})
                                scenario_desc = str(scenario_data.get('description', '') or '')
                            else:
                                scenario_name = key[:-5]
                                scenario_config = dict(scenario_data or {})
                                scenario_desc = str(scenario_data.get('description', '') if isinstance(scenario_data, dict) else '')
                            scenarios.append({
                                'name': scenario_name,
                                'description': scenario_desc,
                                'config': scenario_config,
                                'created_at': scenario_data.get('created_at', datetime.now().isoformat())
                            })
                        except Exception as e:
                            logger.warning(f"Erreur lecture scénario {key}: {e}")
            except Exception as e:
                logger.warning(f"Listing ArtifactStore échoué (fallback filesystem): {e}")

        # Fallback vers filesystem local
        if not scenarios:
            scenarios_dir = f'projects/{project_id}/scenarios'
            if os.path.exists(scenarios_dir):
                for file_path in os.listdir(scenarios_dir):
                    if file_path.endswith('.json'):
                        scenario_path = f'{scenarios_dir}/{file_path}'
                        with open(scenario_path, 'r', encoding='utf-8') as f:
                            scenario_data = json.load(f)
                            if isinstance(scenario_data, dict) and 'config' in scenario_data:
                                scenario_name = str(scenario_data.get('name') or file_path[:-5])
                                scenario_config = dict(scenario_data.get('config', {}) or {})
                                scenario_desc = str(scenario_data.get('description', '') or '')
                            else:
                                scenario_name = file_path[:-5]
                                scenario_config = dict(scenario_data or {})
                                scenario_desc = str(scenario_data.get('description', '') if isinstance(scenario_data, dict) else '')
                            scenarios.append({
                                'name': scenario_name,
                                'description': scenario_desc,
                                'config': scenario_config,
                                'created_at': os.path.getmtime(scenario_path)
                            })

        scenarios.sort(key=lambda x: str(x.get('created_at', '')), reverse=True)

        return jsonify(scenarios)

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        })


def register_project_routes(app):
    """Enregistre le blueprint des projets (compatibilité descendante)."""
    if 'projects' not in app.blueprints:
        app.register_blueprint(bp_projects)
