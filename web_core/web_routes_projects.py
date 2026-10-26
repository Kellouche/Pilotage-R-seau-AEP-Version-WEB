#!/usr/bin/env python3
"""
Routes Flask pour la gestion des projets HydroPilot (Blueprint).
"""

from datetime import datetime
from pathlib import Path
import json
import os
import shutil

from flask import Blueprint, current_app, jsonify, render_template, request

from core.project_manager import create_project
from core.results_manager import load_results, ResultsNotFoundError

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

        project_dir = create_project(raw_project_name, temp_path)
        project_id = project_dir.name

        # Enregistrement multi-tenant dans la base de données
        with get_db_session() as session:
            target_org_id = org.id if org else None
            if not target_org_id:
                default_org = session.execute(select(Organization).limit(1)).scalar_one_or_none()
                if default_org:
                    target_org_id = default_org.id

            if target_org_id:
                existing = session.execute(
                    select(Project).where((Project.id == project_id) | (Project.slug == project_id))
                ).scalar_one_or_none()
                if not existing:
                    db_proj = Project(
                        id=project_id,
                        name=raw_project_name,
                        slug=project_id,
                        org_id=target_org_id,
                        created_by_id=getattr(actor, 'id', None) if actor else None,
                        source_inp_key=clean_filename,
                        nodes_count=len(nodes) if 'nodes' in locals() else 0,
                        pipes_count=len(links) if 'links' in locals() else 0,
                    )
                    session.add(db_proj)
                    session.commit()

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

            for p in db_projects:
                project_id = p.slug or p.id
                project_path = os.path.join(projects_dir, project_id)
                status = getattr(p, 'status', 'NEW') or 'NEW'
                date = p.created_at.strftime('%Y-%m-%d %H:%M:%S') if p.created_at else ''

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
        project_path = f'projects/{project_id}'

        if not os.path.exists(project_path):
            return jsonify({'success': False, 'error': 'Projet non trouvé'}), 404

        # Libérer les handles de fichiers EPANET / epyt ouverts
        import gc
        gc.collect()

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
    project_path = f'projects/{project_id}'
    if not os.path.exists(project_path):
        return jsonify({'error': 'Projet non trouvé'}), 404

    try:
        results = load_results(Path(project_path), load_export=True)
        return jsonify({'success': True, 'results': results})
    except Exception as e:
        return jsonify({'error': f'Erreur lors du chargement: {str(e)}'}), 500


@bp_projects.route('/get_project_results/<project_id>')
@require_project_access(min_role="viewer")
def get_project_results(project_id):
    """Retourne les résultats complets d'un projet."""
    try:
        project_path = Path(f'projects/{project_id}')

        try:
            results = load_results(project_path, load_export=True)
        except ResultsNotFoundError:
            return jsonify({'error': 'Résultats non trouvés'}), 404

        return jsonify(results)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@bp_projects.route('/save_scenario/<project_id>', methods=['POST'])
@require_project_access(min_role="engineer")
def save_scenario(project_id):
    """Sauvegarde un scénario de simulation."""
    try:
        data = request.get_json()

        scenarios_dir = f'projects/{project_id}/scenarios'
        os.makedirs(scenarios_dir, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        scenario_name = (
            str(data.get('scenario_name') or data.get('name') or f'scenario_{timestamp}')
            .strip()
            .replace('/', '_')
            .replace('\\', '_')
        )
        scenario_path = f'{scenarios_dir}/{scenario_name}.json'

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
        scenarios_dir = f'projects/{project_id}/scenarios'

        if not os.path.exists(scenarios_dir):
            return jsonify([])

        scenarios = []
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

        scenarios.sort(key=lambda x: x['created_at'], reverse=True)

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
