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
from core.inp_parser import parse_inp_file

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


@bp_projects.route('/delete_project/<project_id>', methods=['DELETE'])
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
    """Liste tous les projets analysés."""
    projects = []
    projects_dir = 'projects'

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

    projects.sort(key=lambda x: x['date'], reverse=True)
    return render_template('projects.html', projects=projects)


@bp_projects.route('/projects_list')
def projects_list():
    """Retourne la liste des projets (JSON)."""
    projects = []
    projects_dir = 'projects'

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

    projects.sort(key=lambda x: x['date'], reverse=True)
    return jsonify({'projects': projects})


@bp_projects.route('/load_project/<project_id>')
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
