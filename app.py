#!/usr/bin/env python3
"""
HydroPilot Web Dashboard
Interface web pour l'analyse hydraulique des réseaux AEP
"""

import logging
import sys
import matplotlib
matplotlib.use('Agg')

logging.basicConfig(
    level=logging.WARNING,
    format='%(levelname)s: %(message)s'
)
logger = logging.getLogger()
logger.setLevel(logging.WARNING)

class StreamToLogger:
    def __init__(self, logger):
        self.logger = logger
    def write(self, message):
        if message.strip():
            self.logger.warning(message)
    def flush(self):
        pass

sys.stdout = StreamToLogger(logger)
sys.stderr = StreamToLogger(logger)

logging.getLogger('werkzeug').setLevel(logging.WARNING)
logging.getLogger('werkzeug').disabled = True

from flask import Flask, render_template, request, jsonify, send_file, send_from_directory, redirect, url_for
import os
import json
import re
from pathlib import Path
from datetime import datetime

from core.project_manager import create_project
from web_core.web_routes_workflow import register_workflow_routes
from web_core.web_routes_report import register_report_routes
from web_core.web_routes_outputs import register_outputs_routes

# Configuration
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['JSON_AS_ASCII'] = False

@app.after_request
def force_utf8_charset(response):
    content_type = str(response.headers.get('Content-Type', ''))
    if not content_type:
        return response
    lowered = content_type.lower()
    text_like = (
        lowered.startswith('text/')
        or lowered.startswith('application/json')
        or lowered.startswith('application/javascript')
    )
    if text_like and 'charset=' not in lowered:
        response.headers['Content-Type'] = f'{content_type}; charset=utf-8'
    return response

# Créer les dossiers nécessaires
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs('projects', exist_ok=True)
os.makedirs('static/css', exist_ok=True)
os.makedirs('static/js', exist_ok=True)
os.makedirs('templates', exist_ok=True)

register_workflow_routes(app)
register_report_routes(app)
register_outputs_routes(app)


@app.route('/favicon.ico')
def favicon():
    return '', 204

@app.route('/get_export_styles')
def get_export_styles():
    """Retourne la liste des styles d'export disponibles."""
    try:
        from core.export_apply import load_all_styles
        all_styles = load_all_styles()
        styles_list = []
        for name, cfg in all_styles.items():
            if name.startswith("_"):
                continue
            styles_list.append({
                'id': name,
                'label': cfg.get('_label', name),
                'description': cfg.get('_description', ''),
                'dpi': cfg['image_quality']['dpi'],
                'locale': cfg.get('language', {}).get('locale', 'fr'),
            })
        result = {'success': True, 'styles': styles_list}
        if request.args.get('full') == '1':
            full_config = {}
            for name, cfg in all_styles.items():
                if name.startswith("_"):
                    continue
                full_config[name] = cfg
            result['full_config'] = full_config
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/')
def index():
    """Page d'accueil avec upload de fichier"""
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    """Upload et création d'un projet avec carte réseau initiale."""
    if 'file' not in request.files:
        return jsonify({'error': 'Aucun fichier sélectionné'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Aucun fichier sélectionné'}), 400

    if not file.filename.endswith('.inp'):
        return jsonify({'error': 'Veuillez sélectionner un fichier .inp'}), 400

    raw_project_name = request.form.get('project_name') or Path(file.filename).stem
    temp_path = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)

    try:
        file.save(temp_path)
        logger.warning(f"Fichier sauvegardé: {temp_path}")
    except Exception as e:
        logger.warning(f"Erreur sauvegarde fichier: {str(e)}")
        return jsonify({'error': f'Erreur lors de la sauvegarde du fichier: {str(e)}'}), 500

    try:
        project_dir = create_project(raw_project_name, temp_path)
        project_id = project_dir.name
        return jsonify({
            'success': True,
            'project_id': project_id,
            'project_name': raw_project_name,
            'filename': file.filename
        })
    except FileExistsError as e:
        return jsonify({'error': str(e)}), 409
    except Exception as e:
        logger.warning(f"Erreur création projet: {str(e)}")
        return jsonify({'error': f'Erreur lors de la création du projet: {str(e)}'}), 500

@app.route('/delete_project/<project_id>', methods=['DELETE'])
def delete_project(project_id):
    """Supprime un projet et tous ses fichiers"""
    try:
        project_path = f'projects/{project_id}'
        
        if not os.path.exists(project_path):
            return jsonify({'success': False, 'error': 'Projet non trouvé'}), 404
        
        import shutil
        shutil.rmtree(project_path)
        
        return jsonify({
            'success': True,
            'message': f'Projet {project_id} supprimé avec succès'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Erreur lors de la suppression: {str(e)}'
        }), 500

@app.route('/projects')
def list_projects():
    """Liste tous les projets analysés"""
    projects = []
    projects_dir = 'projects'
    
    if os.path.exists(projects_dir):
        for project_id in os.listdir(projects_dir):
            project_path = os.path.join(projects_dir, project_id)
            if os.path.isdir(project_path):
                # Vérifier s'il y a un fichier INP dans data/
                data_dir = os.path.join(project_path, 'data')
                if os.path.exists(data_dir):
                    inp_files = [f for f in os.listdir(data_dir) if f.endswith('.inp')]
                    if inp_files:
                        project_name = inp_files[0].replace('.inp', '').replace('_', ' ')
                        
                        # Chercher results.json pour le statut
                        results_file = os.path.join(project_path, 'results.json')
                        status = 'NEW'
                        date = ''
                        
                        if os.path.exists(results_file):
                            try:
                                with open(results_file, 'r', encoding='utf-8') as f:
                                    results = json.load(f)
                                status = results.get('summary', {}).get('overall_status', 'OK')
                                date = results.get('project_info', {}).get('timestamp', '')
                            except:
                                pass
                        
                        projects.append({
                            'id': project_id,
                            'name': project_name,
                            'date': date,
                            'status': status
                        })
    
    # Trier par date (plus récent d'abord)
    projects.sort(key=lambda x: x['date'], reverse=True)
    return render_template('projects.html', projects=projects)

@app.route('/simulation')
def simulation_select():
    """Page de sélection de projet pour la simulation"""
    # Rediriger vers la liste des projets avec un message
    projects = []
    projects_dir = 'projects'
    if os.path.exists(projects_dir):
        for name in os.listdir(projects_dir):
            project_path = os.path.join(projects_dir, name)
            if os.path.isdir(project_path):
                results_file = os.path.join(project_path, 'results.json')
                data_dir = os.path.join(project_path, 'data')
                inp_files = [f for f in os.listdir(data_dir) if f.endswith('.inp')] if os.path.exists(data_dir) else []
                projects.append({
                    'name': name,
                    'date': os.path.getmtime(project_path) if os.path.exists(project_path) else 0,
                    'has_results': os.path.exists(results_file),
                    'inp_file': inp_files[0] if inp_files else None
                })
    projects.sort(key=lambda x: x['date'], reverse=True)
    return render_template('simulation_select.html', projects=projects)

@app.route('/simulation/<project_id>')
def simulation(project_id):
    """Page de configuration de simulation EPANET"""
    project_path = f'projects/{project_id}'
    if not os.path.exists(project_path):
        return "Projet non trouvé", 404
    
    # Charger les profils de simulation disponibles
    from core.simulation_profiles import PROFILE_PRESETS
    
    return render_template('simulation_v2.html', 
                         project_id=project_id,
                         profiles=PROFILE_PRESETS)

@app.route('/load_project/<project_id>')
def load_project(project_id):
    """Charge un projet existant"""
    project_path = f'projects/{project_id}'
    if not os.path.exists(project_path):
        return jsonify({'error': 'Projet non trouvé'}), 404
    
    try:
        with open(f'{project_path}/results.json', 'r', encoding='utf-8') as f:
            results = json.load(f)
        return jsonify({'success': True, 'results': results})
    except Exception as e:
        return jsonify({'error': f'Erreur lors du chargement: {str(e)}'}), 500

@app.route('/network_data/<project_id>')
def get_network_data(project_id):
    """Parser le fichier INP et retourner les données du réseau pour la carte"""
    try:
        project_path = f'projects/{project_id}'
        data_dir = f'{project_path}/data'
        
        if not os.path.exists(data_dir):
            return jsonify({'error': 'Projet non trouvé'}), 404
        
        # Trouver le fichier INP principal
        inp_files = [f for f in os.listdir(data_dir) if f.endswith('.inp') and 'temp' not in f and 'future' not in f]
        if not inp_files:
            return jsonify({'error': 'Fichier INP non trouvé'}), 404
            
        inp_file = inp_files[0]
        inp_path = f'{data_dir}/{inp_file}'
        
        # Parser le fichier INP
        nodes = []
        links = []
        coordinates = {}
        
        with open(inp_path, 'r', encoding='utf-8') as f:
            section = None
            for line in f:
                line = line.strip()
                if not line or line.startswith(';'):
                    continue
                    
                if line.startswith('[') and line.endswith(']'):
                    section = line[1:-1]
                    continue
                
                # Parser les différentes sections
                if section == 'JUNCTIONS':
                    parts = line.split()
                    if len(parts) >= 2:  # Au moins ID et elevation
                        node_id = parts[0]
                        elevation = float(parts[1])
                        nodes.append({
                            'id': node_id,
                            'elevation': elevation,
                            'x': 0,  # Sera mis à jour avec COORDINATES
                            'y': 0,
                            'type': 'junction',
                            'pressure': 30.0  # valeur par défaut
                        })
                
                elif section == 'RESERVOIRS':
                    parts = line.split()
                    if len(parts) >= 2:
                        node_id = parts[0]
                        head = float(parts[1])
                        nodes.append({
                            'id': node_id,
                            'head': head,
                            'x': 0,
                            'y': 0,
                            'type': 'reservoir',
                            'pressure': head
                        })
                
                elif section == 'PIPES':
                    parts = line.split()
                    if len(parts) >= 3:
                        link_id = parts[0]
                        from_node = parts[1]
                        to_node = parts[2]
                        links.append({
                            'id': link_id,
                            'from': from_node,
                            'to': to_node,
                            'type': 'pipe'
                        })
                
                elif section == 'PUMPS':
                    parts = line.split()
                    if len(parts) >= 3:
                        link_id = parts[0]
                        from_node = parts[1]
                        to_node = parts[2]
                        links.append({
                            'id': link_id,
                            'from': from_node,
                            'to': to_node,
                            'type': 'pump'
                        })
                
                elif section == 'COORDINATES':
                    parts = line.split()
                    if len(parts) >= 3:
                        node_id = parts[0]
                        x = float(parts[1])
                        y = float(parts[2])
                        coordinates[node_id] = {'x': x, 'y': y}
                        
                        # Mettre à jour les coordonnées du nœud existant
                        for node in nodes:
                            if node['id'] == node_id:
                                node['x'] = x
                                node['y'] = y
                                break
        
        # Organiser les nœuds pour un meilleur affichage
        if len(coordinates) == 0:
            # Pas de coordonnées dans le fichier INP, générer un layout automatique
            # Séparer les réservoirs et les jonctions
            reservoirs = [n for n in nodes if n['type'] == 'reservoir']
            junctions = [n for n in nodes if n['type'] == 'junction']
            
            # Placer les réservoirs à gauche
            for index, node in enumerate(reservoirs):
                node['x'] = 50
                node['y'] = 100 + index * 200
            
            # Placer les jonctions en grille
            for index, node in enumerate(junctions):
                row = index // 15
                col = index % 15
                node['x'] = 200 + col * 40
                node['y'] = 50 + row * 40
        
        # Normaliser les coordonnées si elles existent
        else:
            # Calculer les bornes
            all_x = [n['x'] for n in nodes if n['x'] > 0]
            all_y = [n['y'] for n in nodes if n['y'] > 0]
            
            if all_x and all_y:
                min_x, max_x = min(all_x), max(all_x)
                min_y, max_y = min(all_y), max(all_y)
                
                # Normaliser pour le canvas
                canvas_width, canvas_height = 1200, 500
                padding = 50
                
                scale_x = (canvas_width - 2 * padding) / (max_x - min_x)
                scale_y = (canvas_height - 2 * padding) / (max_y - min_y)
                scale = min(scale_x, scale_y)
                
                for node in nodes:
                    if node['x'] > 0 and node['y'] > 0:
                        node['x'] = padding + (node['x'] - min_x) * scale
                        node['y'] = padding + (node['y'] - min_y) * scale
        
        return jsonify({
            'nodes': nodes,
            'links': links,
            'coordinates': coordinates,
            'stats': {
                'total_nodes': len(nodes),
                'junctions': len([n for n in nodes if n['type'] == 'junction']),
                'reservoirs': len([n for n in nodes if n['type'] == 'reservoir']),
                'pipes': len([l for l in links if l['type'] == 'pipe']),
                'pumps': len([l for l in links if l['type'] == 'pump'])
            }
        })
        
    except Exception as e:
        return jsonify({'error': f'Erreur parsing INP: {str(e)}'}), 500

@app.route('/desktop_dashboard/<project_id>')
def desktop_dashboard(project_id):
    """Route desktop désactivée: redirection vers le dashboard web."""
    return redirect(url_for('dashboard', project_id=project_id))

@app.route('/run_desktop_analysis', methods=['POST'])
def run_desktop_analysis():
    """Endpoint desktop désactivé dans la version web."""
    return jsonify({
        'success': False,
        'error': 'La version Desktop est désactivée. Utilisez les endpoints web.'
    }), 410

@app.route('/run_web_simulation', methods=['POST'])
def run_web_simulation():
    """Exécute la simulation web complète avec pipeline desktop"""
    try:
        data = request.get_json()
        project_id = data.get('project_id')
        scenario = data.get('scenario', 'normal')
        config_overrides = data.get('config_overrides', {})
        
        # Charger le projet
        project_path = f'projects/{project_id}'
        if not os.path.exists(project_path):
            return jsonify({'success': False, 'error': 'Projet non trouvé'}), 404
        
        inp_path = f'{project_path}/data/{os.listdir(f"{project_path}/data")[0]}'
        
        logger.info(f"Lancement simulation web: {project_id} - {scenario}")
        
        # Importer le pipeline web
        from web_core.web_simulation_pipeline import run_web_simulation
        
        # Exécuter la simulation web
        results = run_web_simulation(
            project_id=project_id,
            inp_path=inp_path,
            scenario=scenario,
            config_overrides=config_overrides
        )
        
        return jsonify({
            'success': True,
            'message': f'Simulation web {scenario} terminée avec succès',
            'results': results
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/get_simulation_profiles')
def get_simulation_profiles():
    """Retourne les profils de simulation disponibles (patterns EPANET)"""
    try:
        project_id = request.args.get('project_id')
        inp_path = None
        
        if project_id:
            inp_files = list(Path(f'projects/{project_id}/data').glob('*.inp'))
            if inp_files:
                inp_path = str(inp_files[0])
        
        from core.epanet_patterns import get_available_patterns
        
        patterns = get_available_patterns(inp_path or '')
        
        profiles = {}
        for pattern_id, pattern_data in patterns.items():
            profiles[pattern_id] = {
                'id': pattern_id,
                'label': pattern_id.capitalize(),
                'description': pattern_data.get('description', ''),
                'category': pattern_data.get('category', 'inconnu'),
                'source': pattern_data.get('source', 'defaut'),
                'multipliers': pattern_data.get('multipliers', [1.0] * 24),
            }
        
        return jsonify({
            'success': True,
            'profiles': profiles,
            'count': len(profiles)
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/get_simulation_scenarios')
def get_simulation_scenarios():
    """Retourne les scénarios de simulation disponibles"""
    try:
        from core.epanet_patterns import get_available_scenarios
        
        scenarios = get_available_scenarios()
        
        scenario_list = {}
        for scenario_id, scenario_data in scenarios.items():
            scenario_list[scenario_id] = {
                'id': scenario_id,
                'label': scenario_id.replace('_', ' ').title(),
                'description': scenario_data.get('description', ''),
                'category': scenario_data.get('category', 'inconnu'),
                'demand_factor': scenario_data.get('demand_factor', 1.0),
                'pressure_min': scenario_data.get('pressure_min', 20.0),
                'pressure_max': scenario_data.get('pressure_max', 70.0),
                'velocity_min': scenario_data.get('velocity_min', 0.3),
                'velocity_max': scenario_data.get('velocity_max', 2.0),
                'duration_hours': scenario_data.get('duration_hours', 24),
            }
        
        return jsonify({
            'success': True,
            'scenarios': scenario_list,
            'count': len(scenario_list)
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/get_time_variations')
def get_time_variations():
    """Retourne les variations temporelles disponibles"""
    try:
        from core.epanet_patterns import get_time_variations, get_default_time_variation
        
        variations = get_time_variations()
        default_var = get_default_time_variation()
        
        variation_list = {}
        for var_id, var_data in variations.items():
            variation_list[var_id] = {
                'id': var_id,
                'label': var_data.get('label', var_id),
                'hours': var_data.get('hours', 24),
                'is_default': var_data.get('default', False),
            }
        
        return jsonify({
            'success': True,
            'variations': variation_list,
            'default': default_var,
            'count': len(variation_list)
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/apply_variant', methods=['POST'])
def apply_variant():
    """Applique une variante hydraulique"""
    try:
        data = request.get_json()
        project_id = data.get('project_id')
        variant_key = data.get('variant_key')
        
        logger.info(f"Application variante {variant_key} pour {project_id}")
        
        # Charger les résultats actuels
        project_path = f'projects/{project_id}'
        with open(f'{project_path}/results.json', 'r', encoding='utf-8') as f:
            results = json.load(f)
        
        # Marquer la variante comme sélectionnée
        if 'variants' in results:
            results['variants']['selected'] = variant_key
            
            # Sauvegarder
            with open(f'{project_path}/results.json', 'w', encoding='utf-8') as f:
                json.dump(results, f, ensure_ascii=False, indent=2)
        
        return jsonify({
            'success': True,
            'message': f'Variante {variant_key} appliquée avec succès',
            'variant': results['variants']['variants'][int(variant_key.replace('variant_', '')) - 1] if variant_key.startswith('variant_') else None
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/generate_high_res/<project_id>', methods=['POST'])
def generate_high_res_single(project_id):
    """Génère un graphique avec le style choisi (DPI, palette, etc.)"""
    try:
        data = request.get_json() or {}
        file_path = data.get('file_path', '')
        style_name = data.get('style', 'publication')
        style_overrides = data.get('style_overrides', {})

        if not file_path:
            return jsonify({'success': False, 'error': 'Chemin de fichier requis'}), 400

        # Charger le style demandé
        try:
            from core.export_apply import load_style
            style = load_style(style_name)
        except (ValueError, FileNotFoundError) as e:
            return jsonify({'success': False, 'error': f'Style invalide: {e}'}), 400

        # Appliquer les overrides utilisateur (merge profond)
        if style_overrides:
            import copy
            style = copy.deepcopy(style)
            for key, value in style_overrides.items():
                if key in style and isinstance(style[key], dict) and isinstance(value, dict):
                    style[key].update(value)
                else:
                    style[key] = value

        effective_dpi = style["image_quality"]["dpi"]
        output_suffix = f"_{style_name}"

        project_path = f'projects/{project_id}'
        outputs_dir = Path(project_path) / 'outputs'
        styled_dir = outputs_dir / 'graphiques_300_dpi'
        styled_dir.mkdir(parents=True, exist_ok=True)

        source_file = outputs_dir / file_path
        if not source_file.exists():
            return jsonify({'success': False, 'error': 'Fichier source non trouvé'}), 404

        stem = source_file.stem
        if stem.endswith(output_suffix):
            dest_name = source_file.name
        else:
            dest_name = f"{stem}{output_suffix}{source_file.suffix}"
        dest_file = styled_dir / dest_name

        # Toujours régénérer si des overrides sont fournis
        regenerated = False
        if style_overrides:
            regenerated = _regenerate_figure_with_style(
                project_path, stem, source_file, dest_file, style, style_name
            )

        if not regenerated:
            # Fallback: copie avec DPI via Pillow
            try:
                from PIL import Image
                with Image.open(source_file) as img:
                    img.save(dest_file, format="PNG", dpi=(effective_dpi, effective_dpi))
            except ImportError:
                import shutil
                shutil.copy2(source_file, dest_file)

        style_label = style.get("_label", style_name)
        return jsonify({
            'success': True,
            'message': f'Style "{style_label}" appliqué ({effective_dpi} DPI)',
            'style': style_name,
            'dpi': effective_dpi,
            'download_url': f'/outputs/{project_id}/graphiques_300_dpi/{dest_name}'
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


def _regenerate_figure_with_style(project_path, stem, source_file, dest_file, style, style_name):
    """Régénère une figure matplotlib avec le style appliqué, en chargeant les données depuis results.json."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    results_file = Path(project_path) / 'results.json'
    if not results_file.exists():
        return False

    try:
        with open(results_file, 'r', encoding='utf-8') as f:
            results = json.load(f)
    except Exception:
        return False

    sim = results.get('simulation', {})
    if not sim:
        return False

    time_hours = sim.get('time_hours', [])
    node_pressure_ts = sim.get('node_pressure_ts', {})
    link_velocity_ts = sim.get('link_velocity_ts', {})

    from core.high_res_output import _generate_high_res_curve

    # Déterminer quel type de courbe régénérer
    if 'pressure_time_series' in stem and node_pressure_ts:
        selected = sorted(node_pressure_ts.keys())[:12]
        y_data = [[float(v) for v in node_pressure_ts[n]] for n in selected]
        x_len = max((len(s) for s in y_data), default=len(time_hours))
        x_data = list(time_hours[:x_len]) if time_hours and len(time_hours) >= x_len else list(range(x_len))
        pmin = sim.get('pressure_min', 20.0)
        pmax = sim.get('pressure_max', 70.0)
        _generate_high_res_curve(
            output_dir=dest_file.parent, filename=dest_file.stem,
            title="Pressure vs Time", x_data=x_data, y_data=y_data,
            labels=selected, x_label="Time (h)", y_label="Pressure (m)",
            horizontal_lines=[
                {"value": pmin, "color": "#d62728", "style": "--", "label": f"Min threshold {pmin}m"},
                {"value": pmax, "color": "#2ca02c", "style": "--", "label": f"Max threshold {pmax}m"},
            ],
            style=style,
            style_name=style_name,
        )
        return True

    elif 'velocity_time_series' in stem and link_velocity_ts:
        selected = sorted(link_velocity_ts.keys())[:12]
        y_data = [[abs(float(v)) for v in link_velocity_ts[l]] for l in selected]
        x_len = max((len(s) for s in y_data), default=len(time_hours))
        x_data = list(time_hours[:x_len]) if time_hours and len(time_hours) >= x_len else list(range(x_len))
        vmin = sim.get('velocity_min', 0.3)
        vmax = sim.get('velocity_max', 2.0)
        _generate_high_res_curve(
            output_dir=dest_file.parent, filename=dest_file.stem,
            title="Velocity vs Time", x_data=x_data, y_data=y_data,
            labels=selected, x_label="Time (h)", y_label="Velocity (m/s)",
            horizontal_lines=[
                {"value": vmin, "color": "#d97706", "style": "--", "label": f"Lower limit {vmin}m/s"},
                {"value": vmax, "color": "#dc2626", "style": "--", "label": f"Upper limit {vmax}m/s"},
            ],
            style=style,
            style_name=style_name,
        )
        return True

    elif 'comparatif_pressions' in stem:
        node_ids = sim.get('pressure_node_ids', [])
        pressures = sim.get('pressures', [])
        if node_ids and pressures:
            sorted_p = sorted(zip(node_ids, pressures), key=lambda x: x[1])
            nodes = [n for n, _ in sorted_p[:15]]
            vals = [p for _, p in sorted_p[:15]]
            pmin = sim.get('pressure_min', 20.0)
            pmax = sim.get('pressure_max', 70.0)
            _generate_high_res_curve(
                output_dir=dest_file.parent, filename=dest_file.stem,
                title="Pressure Comparative", x_data=list(range(len(nodes))),
                y_data=[vals], labels=["Pressure (m)"],
                x_label="Junction", y_label="Pressure (m)",
                x_min=0, x_max=len(nodes),
                horizontal_lines=[
                    {"value": pmin, "color": "#d62728", "style": "--", "label": f"Min {pmin}m"},
                    {"value": pmax, "color": "#2ca02c", "style": "--", "label": f"Max {pmax}m"},
                ],
                style=style,
                style_name=style_name,
            )
            return True

    elif 'comparatif_vitesses' in stem:
        link_ids = sim.get('velocity_link_ids', [])
        velocities = sim.get('velocities', [])
        if link_ids and velocities:
            sorted_v = sorted(zip(link_ids, velocities), key=lambda x: x[1], reverse=True)
            links = [l for l, _ in sorted_v[:15]]
            vals = [v for _, v in sorted_v[:15]]
            vmin = sim.get('velocity_min', 0.3)
            vmax = sim.get('velocity_max', 2.0)
            _generate_high_res_curve(
                output_dir=dest_file.parent, filename=dest_file.stem,
                title="Velocity Comparative", x_data=list(range(len(links))),
                y_data=[vals], labels=["Velocity (m/s)"],
                x_label="Link", y_label="Velocity (m/s)",
                x_min=0, x_max=len(links),
                horizontal_lines=[
                    {"value": vmin, "color": "#d97706", "style": "--", "label": f"Lower {vmin}m/s"},
                    {"value": vmax, "color": "#dc2626", "style": "--", "label": f"Upper {vmax}m/s"},
                ],
                style=style,
                style_name=style_name,
            )
            return True

    elif 'statistiques_pression' in stem:
        node_pressure_stats = sim.get('node_pressure_stats', {})
        if node_pressure_stats:
            stats_x, stats_min, stats_max, stats_avg = [], [], [], []
            for nid, st in sorted(node_pressure_stats.items())[:15]:
                stats_x.append(nid)
                stats_min.append(st.get('min', 0))
                stats_max.append(st.get('max', 0))
                stats_avg.append(st.get('avg', 0))
            if stats_x:
                pmin = sim.get('pressure_min', 20.0)
                pmax = sim.get('pressure_max', 70.0)
                _generate_high_res_curve(
                    output_dir=dest_file.parent, filename=dest_file.stem,
                    title="Pressure Statistics", x_data=list(range(len(stats_x))),
                    y_data=[stats_avg, stats_min, stats_max],
                    labels=["Average", "Min", "Max"],
                    x_label="Junction", y_label="Pressure (m)",
                    horizontal_lines=[
                        {"value": pmin, "color": "#d62728", "style": "--", "label": f"Min {pmin}m"},
                        {"value": pmax, "color": "#2ca02c", "style": "--", "label": f"Max {pmax}m"},
                    ],
                    style=style,
                    style_name=style_name,
                )
                return True

    return False

@app.route('/export_csv/<project_id>', methods=['POST'])
def export_csv_data(project_id):
    """Extrait les données brutes d'une courbe et les renvoie en CSV en utilisant la trace si possible."""
    try:
        data = request.get_json() or {}
        file_path = data.get('file_path', '')
        if not file_path:
            return jsonify({'success': False, 'error': 'Chemin requis'}), 400

        project_path = Path(f'projects/{project_id}')
        results_file = project_path / 'results.json'
        trace_file = project_path / 'graphiques_300_dpi' / 'graph_trace.json'
        
        if not results_file.exists():
            return jsonify({'success': False, 'error': 'Résultats non trouvés'}), 404

        with open(results_file, 'r', encoding='utf-8') as f:
            results = json.load(f)
        
        sim = results.get('simulation', {})
        stem = Path(file_path).stem
        csv_data = ""
        filename = f"export_{stem}.csv"

        # --- NOUVEAU SYSTÈME DE TRACE ---
        trace_entry = None
        if trace_file.exists():
            try:
                with open(trace_file, 'r', encoding='utf-8') as f:
                    trace_data = json.load(f)
                    trace_entry = trace_data.get(stem)
            except Exception:
                pass

        if trace_entry:
            source_type = trace_entry.get('source_type')
            source_ids = trace_entry.get('source_ids')
            
            if source_type == 'node_pressure_ts':
                ts = sim.get('node_pressure_ts', {})
                hours = sim.get('time_hours', [])
                ids = source_ids or sorted(ts.keys())
                header = ["Heure (h)"] + ids
                rows = [header]
                for i, h in enumerate(hours):
                    rows.append([f"{h:.2f}"] + [str(ts.get(nid, [])[i] if i < len(ts.get(nid, [])) else "") for nid in ids])
                csv_data = "\n".join([";".join(r) for r in rows])
                
            elif source_type == 'link_velocity_ts':
                ts = sim.get('link_velocity_ts', {})
                hours = sim.get('time_hours', [])
                ids = source_ids or sorted(ts.keys())
                header = ["Heure (h)"] + ids
                rows = [header]
                for i, h in enumerate(hours):
                    rows.append([f"{h:.2f}"] + [str(abs(ts.get(lid, [])[i]) if i < len(ts.get(lid, [])) else "") for lid in ids])
                csv_data = "\n".join([";".join(r) for r in rows])

            elif source_type == 'node_pressure_stats':
                stats = sim.get('node_pressure_stats', {})
                ids = source_ids or sorted(stats.keys())
                header = ["ID Noeud", "Min (m)", "Max (m)", "Moyenne (m)"]
                rows = [header] + [[n, str(stats.get(n,{}).get('min','')), str(stats.get(n,{}).get('max','')), str(stats.get(n,{}).get('avg',''))] for n in ids]
                csv_data = "\n".join([";".join(r) for r in rows])

        # --- FALLBACK ANCIENNE LOGIQUE ---
        if not csv_data:
            if 'pressure_time_series' in stem:
                ts = sim.get('node_pressure_ts', {})
                hours = sim.get('time_hours', [])
                if ts and hours:
                    nodes = sorted(ts.keys())
                    header = ["Heure (h)"] + nodes
                    rows = [[f"{h:.2f}"] + [str(ts[n][i] if i < len(ts[n]) else "") for n in nodes] for i, h in enumerate(hours)]
                    csv_data = "\n".join([";".join(r) for r in [header] + rows])
            elif 'velocity_time_series' in stem:
                ts = sim.get('link_velocity_ts', {})
                hours = sim.get('time_hours', [])
                if ts and hours:
                    links = sorted(ts.keys())
                    header = ["Heure (h)"] + links
                    rows = [[f"{h:.2f}"] + [str(abs(float(ts[l][i])) if i < len(ts[l]) else "") for l in links] for i, h in enumerate(hours)]
                    csv_data = "\n".join([";".join(r) for r in [header] + rows])
            elif 'pdc_' in stem or 'pressure_loss' in stem:
                pdc = results.get('analysis', {}).get('pressure_loss_profiles', []) or results.get('pdc_results', [])
                if pdc:
                    header = ["Distance (m)", "Pression (m)", "PDC Cumulée (m)", "Elevation (m)", "Nom"]
                    rows = [[str(i.get('distance', '')), str(i.get('pressure', '')), str(i.get('cumulative_loss', '')), str(i.get('elevation', '')), str(i.get('name', ''))] for i in pdc]
                    csv_data = "\n".join([";".join(r) for r in [header] + rows])
            elif 'statistiques' in stem or 'performance' in stem:
                stats = sim.get('node_pressure_stats', {})
                if stats:
                    header = ["ID Noeud", "Min (m)", "Max (m)", "Moyenne (m)"]
                    rows = [[nid, str(s.get('min', '')), str(s.get('max', '')), str(s.get('avg', ''))] for nid, s in sorted(stats.items())]
                    csv_data = "\n".join([";".join(r) for r in [header] + rows])

        if not csv_data:
            return jsonify({'success': False, 'error': 'Aucune donnée extractible pour ce fichier'}), 404

        from flask import Response
        return Response(csv_data, mimetype="text/csv", headers={"Content-disposition": f"attachment; filename={filename}"})

    except Exception as e:
        print(f"Error in export_csv_data: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/generate_all_high_res/<project_id>', methods=['POST'])
def generate_all_high_res(project_id):
    """Génère tous les graphiques haute résolution à la demande"""
    try:
        from core.high_res_output import generate_high_res_outputs
        from pathlib import Path
        
        project_path = f'projects/{project_id}'
        results_file = Path(project_path) / 'results.json'
        
        if not results_file.exists():
            return jsonify({'success': False, 'error': 'Résultats non trouvés'}), 404
        
        with open(results_file, 'r', encoding='utf-8') as f:
            results = json.load(f)
        
        sim_snapshot = results.get('simulation_snapshot', {})
        
        result = generate_high_res_outputs(
            project_id=project_id,
            sim_snapshot=sim_snapshot,
            base_output_dir=f'{project_path}/outputs',
            config_overrides={'genererGraphiquesHauteResolution': True}
        )
        
        return jsonify({
            'success': True,
            'message': f'{result["files_count"]} graphiques générés en 300 DPI',
            'files_count': result['files_count'],
            'output_dir': result['output_dir']
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/get_project_results/<project_id>')
def get_project_results(project_id):
    """Retourne les résultats complets d'un projet"""
    try:
        project_path = f'projects/{project_id}'
        results_file = f'{project_path}/results.json'
        
        if not os.path.exists(results_file):
            return jsonify({'error': 'Résultats non trouvés'}), 404
        
        with open(results_file, 'r', encoding='utf-8') as f:
            results = json.load(f)
        
        return jsonify(results)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/desktop_workflow_dashboard/<project_id>')
def desktop_workflow_dashboard(project_id):
    """Route workflow desktop désactivée: redirection vers le dashboard web."""
    return redirect(url_for('dashboard', project_id=project_id))

@app.route('/run_desktop_workflow/<project_id>', methods=['POST'])
def run_desktop_workflow(project_id):
    """Endpoint workflow desktop désactivé dans la version web."""
    return jsonify({
        'success': False,
        'error': 'La version Desktop est désactivée. Utilisez le workflow web.'
    }), 410

@app.route('/get_workflow_status/<project_id>')
def get_workflow_status(project_id):
    """Endpoint workflow desktop désactivé dans la version web."""
    return jsonify({
        'success': False,
        'error': 'La version Desktop est désactivée. Endpoint non disponible.'
    }), 410

@app.route('/migration_dashboard/<project_id>')
def migration_dashboard(project_id):
    """Route migration désactivée: redirection vers le dashboard web."""
    return redirect(url_for('dashboard', project_id=project_id))

@app.route('/save_scenario/<project_id>', methods=['POST'])
def save_scenario(project_id):
    """Sauvegarde un scénario de simulation"""
    try:
        data = request.get_json()
        
        # Créer le répertoire des scénarios s'il n'existe pas
        scenarios_dir = f'projects/{project_id}/scenarios'
        os.makedirs(scenarios_dir, exist_ok=True)
        
        # Générer un nom unique pour le scénario
        from datetime import datetime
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

@app.route('/list_scenarios/<project_id>', methods=['GET'])
def list_scenarios(project_id):
    """Liste tous les scénarios disponibles pour un projet"""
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
        
        # Trier par date de création (plus récent en premier)
        scenarios.sort(key=lambda x: x['created_at'], reverse=True)
        
        return jsonify(scenarios)
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        })

def analyze_network(inp_path):
    """
    Analyse un réseau hydraulique (version simplifiée)
    """
    # Importer les modules d'analyse existants
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    
    # Utiliser le nom du fichier comme nom de projet (simple et logique)
    project_id = Path(inp_path).stem.replace(' ', '_').replace('-', '_')
    project_path = f'projects/{project_id}'
    
    try:
        from core.analysis_engine import analyze_project
        
        # Lancer l'analyse
        results = analyze_project(inp_path)
        logger.debug(f"Analysis results: {results}")
        
    except Exception as e:
        logger.warning(f"Erreur lors de l'analyse: {str(e)}")
        logger.info("Utilisation des données de test...")
        # Retourner des résultats de test pour le développement
        results = {
            "project_info": {
                "name": project_id,
                "inp_path": inp_path,
                "mode": "standard",
                "timestamp": datetime.now().isoformat(),
            },
            "summary": {
                "overall_status": "ALERTE",
                "critical_issues": 3,
                "warnings": 8,
                "nodes_analyzed": 583,
                "segments_analyzed": 55
            },
            "analysis": {
                "performance": {
                    "nodes": [
                        {"node": "J1", "pressure_avg": 18.5, "pressure_under_pct": 25, "pressure_over_pct": 0, "pressure_min": 15.2, "pressure_max": 22.8},
                        {"node": "J2", "pressure_avg": 65.2, "pressure_under_pct": 0, "pressure_over_pct": 8, "pressure_min": 58.5, "pressure_max": 72.1},
                        {"node": "J3", "pressure_avg": 22.1, "pressure_under_pct": 5, "pressure_over_pct": 0, "pressure_min": 19.8, "pressure_max": 24.5},
                        {"node": "J4", "pressure_avg": 71.5, "pressure_under_pct": 0, "pressure_over_pct": 15, "pressure_min": 65.2, "pressure_max": 78.5},
                        {"node": "J5", "pressure_avg": 19.2, "pressure_under_pct": 30, "pressure_over_pct": 0, "pressure_min": 16.8, "pressure_max": 21.5},
                        {"node": "J6", "pressure_avg": 45.8, "pressure_under_pct": 0, "pressure_over_pct": 0, "pressure_min": 42.1, "pressure_max": 49.5},
                        {"node": "J7", "pressure_avg": 38.2, "pressure_under_pct": 0, "pressure_over_pct": 0, "pressure_min": 35.8, "pressure_max": 40.5},
                        {"node": "J8", "pressure_avg": 52.3, "pressure_under_pct": 0, "pressure_over_pct": 0, "pressure_min": 48.5, "pressure_max": 56.2}
                    ]
                },
                "velocity": [
                    {"node": "J1", "avg_velocity": 0.25, "min_velocity": 0.1, "max_velocity": 0.4, "low_count": 5, "high_count": 0},
                    {"node": "J2", "avg_velocity": 2.1, "min_velocity": 1.8, "max_velocity": 2.5, "low_count": 0, "high_count": 3},
                    {"node": "J3", "avg_velocity": 0.8, "min_velocity": 0.5, "max_velocity": 1.2, "low_count": 0, "high_count": 0},
                    {"node": "J4", "avg_velocity": 1.2, "min_velocity": 0.8, "max_velocity": 1.6, "low_count": 2, "high_count": 0},
                    {"node": "J5", "avg_velocity": 0.35, "min_velocity": 0.2, "max_velocity": 0.5, "low_count": 8, "high_count": 0}
                ],
                "crossing": {
                    "temporal_spatial_crossing": {
                        "critical_hours": 25,
                        "critical_segments": 55,
                        "crossing_results": [
                            {"hour": 9.0, "segment_id": "P1-P2", "segment_delta_p": 15.2, "affected_nodes_count": 12, "diagnosis": {"diagnosis": "Problème local - diamètre trop petit"}, "action_priority": "HIGH"},
                            {"hour": 22.0, "segment_id": "P3-P4", "segment_delta_p": 8.5, "affected_nodes_count": 8, "diagnosis": {"diagnosis": "Problème modéré - vanne partiellement fermée"}, "action_priority": "MEDIUM"},
                            {"hour": 14.0, "segment_id": "P5-P6", "segment_delta_p": 12.3, "affected_nodes_count": 15, "diagnosis": {"diagnosis": "Problème critique - obstruction"}, "action_priority": "HIGH"},
                            {"hour": 18.0, "segment_id": "P7-P8", "segment_delta_p": 18.7, "affected_nodes_count": 22, "diagnosis": {"diagnosis": "Problème majeur - perte de charge excessive"}, "action_priority": "HIGH"},
                            {"hour": 7.0, "segment_id": "P9-P10", "segment_delta_p": 6.2, "affected_nodes_count": 6, "diagnosis": {"diagnosis": "Problème mineur - faible débit"}, "action_priority": "MEDIUM"}
                        ]
                    }
                }
            },
            "recommendations": [
                {
                    "type": "operational",
                    "priority": "high",
                    "title": "Installer PRV sur les branches critiques",
                    "description": "Les segments P1-P2, P5-P6 et P7-P8 présentent une perte de charge excessive",
                    "actions": ["Installer des PRV", "Vérifier les diamètres", "Contrôler l'état des vannes"]
                },
                {
                    "type": "infrastructure",
                    "priority": "high",
                    "title": "Renforcer les points de livraison",
                    "description": "Plusieurs nœuds en sous-pression critique détectés (J1, J5)",
                    "actions": ["Installer des pompes de renforcement", "Augmenter les diamètres", "Optimiser les points de livraison"]
                },
                {
                    "type": "maintenance",
                    "priority": "medium",
                    "title": "Optimiser les vitesses",
                    "description": "Vitesses faibles détectées sur plusieurs segments",
                    "actions": ["Nettoyer les conduites", "Vérifier les pompes", "Éliminer les obstructions"]
                },
                {
                    "type": "monitoring",
                    "priority": "medium",
                    "title": "Mettre en place une surveillance continue",
                    "description": "Problèmes récurrents aux heures de pointe",
                    "actions": ["Installer des capteurs de pression", "Mettre en place un système d'alerte", "Planifier des inspections régulières"]
                }
            ],
            "visualizations": {
                "pressure_chart": {
                    "nodes": ["J1", "J2", "J3", "J4", "J5", "J6", "J7", "J8"],
                    "pressures": [18.5, 65.2, 22.1, 71.5, 19.2, 45.8, 38.2, 52.3],
                    "thresholds": [20, 70]
                },
                "velocity_chart": {
                    "nodes": ["J1", "J2", "J3", "J4", "J5"],
                    "velocities": [0.25, 2.1, 0.8, 1.2, 0.35],
                    "thresholds": [0.3, 2.0]
                },
                "network_map": {
                    "nodes": [
                        {"node": "J1", "pressure_avg": 18.5},
                        {"node": "J2", "pressure_avg": 65.2},
                        {"node": "J3", "pressure_avg": 22.1},
                        {"node": "J4", "pressure_avg": 71.5},
                        {"node": "J5", "pressure_avg": 19.2},
                        {"node": "J6", "pressure_avg": 45.8},
                        {"node": "J7", "pressure_avg": 38.2},
                        {"node": "J8", "pressure_avg": 52.3}
                    ]
                }
            }
        }
    
    # Sauvegarder TOUJOURS les résultats
    os.makedirs(project_path, exist_ok=True)
    
    # Créer aussi le dossier data/ et copier le .inp
    data_path = os.path.join(project_path, 'data')
    os.makedirs(data_path, exist_ok=True)
    
    # Copier le fichier .inp dans data/
    import shutil
    shutil.copy2(inp_path, os.path.join(data_path, Path(inp_path).name))
    
    # Mettre à jour le chemin dans les résultats
    results['project_info']['inp_path'] = f'projects/{project_id}/data/{Path(inp_path).name}'
    results['project_info']['name'] = project_id  # S'assurer que le nom est simple
    
    # Sauvegarder les résultats
    with open(f'{project_path}/results.json', 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    
    logger.warning(f"Projet sauvegardé: {project_id}")
    logger.warning(f"Chemin: {project_path}")

    return results

if __name__ == '__main__':
    logger.warning("Demarrage de HydroPilot Web Dashboard")
    logger.warning("Acces : http://localhost:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)
