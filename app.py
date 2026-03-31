#!/usr/bin/env python3
"""
HydroPilot Web Dashboard
Interface web pour l'analyse hydraulique des réseaux AEP
"""

import logging
import sys
import matplotlib
from collections import defaultdict, deque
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

# Critical paths analysis helpers
def load_network(project_id):
    """Load nodes and links from INP file and return adjacency list."""
    project_path = f'projects/{project_id}'
    data_dir = f'{project_path}/data'
    inp_files = [f for f in os.listdir(data_dir) if f.endswith('.inp') and 'temp' not in f and 'future' not in f]
    if not inp_files:
        return [], [], defaultdict(list)  # Return empty lists and empty adjacency dict
    inp_file = inp_files[0]
    inp_path = f'{data_dir}/{inp_file}'
    
    nodes = []  # list of dicts with id, type, x, y
    links = []  # list of dicts with id, from, to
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
            if section == 'JUNCTIONS':
                parts = line.split()
                if len(parts) >= 2:
                    node_id = parts[0]
                    elevation = float(parts[1])
                    nodes.append({
                        'id': node_id,
                        'elevation': elevation,
                        'x': 0,
                        'y': 0,
                        'type': 'junction'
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
                        'type': 'reservoir'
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
                    for node in nodes:
                        if node['id'] == node_id:
                            node['x'] = x
                            node['y'] = y
                            break
    # Normalize coordinates if exist
    if coordinates:
        all_x = [n['x'] for n in nodes if n['x'] > 0]
        all_y = [n['y'] for n in nodes if n['y'] > 0]
        if all_x and all_y:
            min_x, max_x = min(all_x), max(all_x)
            min_y, max_y = min(all_y), max(all_y)
            canvas_width, canvas_height = 1200, 500
            padding = 50
            scale_x = (canvas_width - 2 * padding) / (max_x - min_x) if max_x != min_x else 1
            scale_y = (canvas_height - 2 * padding) / (max_y - min_y) if max_y != min_y else 1
            scale = min(scale_x, scale_y)
            for node in nodes:
                if node['x'] > 0 and node['y'] > 0:
                    node['x'] = padding + (node['x'] - min_x) * scale
                    node['y'] = padding + (node['y'] - min_y) * scale
    else:
        # Auto layout
        reservoirs = [n for n in nodes if n['type'] == 'reservoir']
        junctions = [n for n in nodes if n['type'] == 'junction']
        for index, node in enumerate(reservoirs):
            node['x'] = 50
            node['y'] = 100 + index * 200
        for index, node in enumerate(junctions):
            row = index // 15
            col = index % 15
            node['x'] = 200 + col * 40
            node['y'] = 50 + row * 40
    # Build adjacency (undirected)
    adj = defaultdict(list)
    for link in links:
        adj[link['from']].append((link['to'], link['id']))
        adj[link['to']].append((link['from'], link['id']))
    return nodes, links, adj

def find_critical_paths(project_id):
    """Compute critical paths from reservoirs to leaf nodes."""
    project_path = f'projects/{project_id}'
    results_file = f'{project_path}/results.json'
    if not os.path.exists(results_file):
        return []
    with open(results_file, 'r', encoding='utf-8') as f:
        results = json.load(f)
    
    # Use existing analysis from decision_intelligence if available
    decision_intel = results.get('decision_intelligence', {})
    critical_analysis = decision_intel.get('critical_paths_analysis', {})
    
    if not critical_analysis:
        # Fallback: return empty list
        return []
    
    nodes, links, adj = load_network(project_id)
    if not nodes:
        return []
    
    # Group by bottleneck conduit (pipe_id)
    bottlenecks = {}
    for leaf, data in critical_analysis.items():
        source = data.get('source', 'Unknown')
        total_head_loss = data.get('total_head_loss_m', 0)
        segments = data.get('segments', [])
        
        # Find segment with highest bottleneck score
        worst_seg = None
        max_score = 0
        for seg in segments:
            score = seg.get('bottleneck_score', 0)
            if score > max_score:
                max_score = score
                worst_seg = seg
        
        if not worst_seg or max_score <= 0:
            continue
            
        pipe_id = worst_seg.get('pipe_id', 'Unknown')
        
        # Keep only the worst path per bottleneck conduit
        if pipe_id not in bottlenecks or total_head_loss > bottlenecks[pipe_id]['total_head_loss']:
            # Try to reconstruct path
            node_path = []
            link_path = []
            if source in adj and leaf in adj:
                visited = {source: None}
                queue = deque([source])
                found = False
                while queue:
                    cur = queue.popleft()
                    if cur == leaf:
                        found = True
                        break
                    for neigh, link_id in adj[cur]:
                        if neigh not in visited:
                            visited[neigh] = (cur, link_id)
                            queue.append(neigh)
                if found:
                    node_path = []
                    link_path = []
                    cur = leaf
                    while cur is not None:
                        node_path.append(cur)
                        prev = visited[cur]
                        if prev is None:
                            break
                        prev_node, link_id = prev
                        link_path.append(link_id)
                        cur = prev_node
                    node_path.reverse()
                    link_path.reverse()
            
            bottlenecks[pipe_id] = {
                'source': source,
                'leaf': leaf,
                'nodes': node_path,
                'links': link_path,
                'source_count': 1,  # Will be updated later
                'bottleneck_score': max_score,
                'bottleneck_pipe': pipe_id,
                'total_head_loss': total_head_loss
            }
    
    # Convert to list and sort by bottleneck score descending
    paths = list(bottlenecks.values())
    paths.sort(key=lambda p: p.get('bottleneck_score', 0), reverse=True)
    
    # Limit to top 5 bottleneck conduits
    paths = paths[:5]
    
    # Determine source count for each path
    if paths:
        reservoirs = [n['id'] for n in nodes if n['type'] == 'reservoir']
        leaf_to_sources = defaultdict(set)
        
        for src in reservoirs:
            visited = {src}
            queue = deque([src])
            while queue:
                cur = queue.popleft()
                for neigh, _ in adj[cur]:
                    if neigh not in visited:
                        visited.add(neigh)
                        queue.append(neigh)
            
            for p in paths:
                if p['leaf'] in visited:
                    leaf_to_sources[p['leaf']].add(src)
        
        for p in paths:
            p['source_count'] = len(leaf_to_sources.get(p['leaf'], {p['source']}))
    
    return paths

# New endpoints
@app.route('/get_critical_paths_data/<project_id>')
def get_critical_paths_data(project_id):
    """Return data for mapping critical paths."""
    try:
        paths = find_critical_paths(project_id)
        project_path = f'projects/{project_id}'
        results_file = f'{project_path}/results.json'
        with open(results_file, 'r', encoding='utf-8') as f:
            results = json.load(f)
        sim = results.get('simulation', {})
        # Build node id -> coordinates lookup
        nodes_info = {n['id']: n for n in sim.get('nodes', [])}  # we don't have nodes in results; need to reload from INP
        # Instead, reuse load_network to get nodes with coordinates
        nodes, _, _ = load_network(project_id)
        node_coords = {n['id']: {'x': n['x'], 'y': n['y']} for n in nodes} if nodes else {}
        # Color mapping by source count
        def get_color(source_count):
            if source_count == 1:
                return '#ff0000'  # red
            elif source_count == 2:
                return '#ffa500'  # orange
            else:
                return '#008000'  # green
        data = []
        for idx, p in enumerate(paths):
            color = get_color(p['source_count'])
            path_nodes = [{'id': nid, 'x': node_coords.get(nid, {}).get('x', 0), 'y': node_coords.get(nid, {}).get('y', 0)} for nid in p['nodes']]
            data.append({
                'id': idx,
                'source_count': p['source_count'],
                'color': color,
                'nodes': path_nodes,
                'links': p['links']
            })
        return jsonify({'success': True, 'paths': data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/get_critical_paths_list/<project_id>')
def get_critical_paths_list(project_id):
    """Return prioritized list of critical paths for dropdown."""
    try:
        paths = find_critical_paths(project_id)
        # Simplify for dropdown: show description
        items = []
        for p in paths:
            desc = f"Chemin de {p['source']} vers {p['leaf']} (sources: {p['source_count']}, longueur: {len(p['nodes'])} noeuds)"
            items.append({
                'id': p['leaf'],  # use leaf node as id (unique per path after deduplication)
                'source': p['source'],
                'leaf': p['leaf'],
                'label': desc,
                'path': p
            })
        return jsonify({'success': True, 'items': items})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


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
            ]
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
            ]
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
                horizontal_lines=[
                    {"value": pmin, "color": "#d62728", "style": "--", "label": f"Min {pmin}m"},
                    {"value": pmax, "color": "#2ca02c", "style": "--", "label": f"Max {pmax}m"},
                ]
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
                horizontal_lines=[
                    {"value": vmin, "color": "#d97706", "style": "--", "label": f"Lower {vmin}m/s"},
                    {"value": vmax, "color": "#dc2626", "style": "--", "label": f"Upper {vmax}m/s"},
                ]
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
                    ]
                )
                return True

    return False

@app.route('/export_csv/<project_id>', methods=['POST'])
def export_csv_data(project_id):
    """Extrait les données brutes d'une courbe et les renvoie en CSV."""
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
        analysis = results.get('analysis', {})
        filename_only = Path(file_path).name
        stem = Path(filename_only).stem
        csv_data = ""
        filename = f"export_{stem}.csv"

        # --- PRIORITÉ 1 : CSV pré-généré dans outputs/courbes/ ---
        if not csv_data:
            courbes_dir = project_path / 'outputs' / 'courbes'
            # Chercher un CSV avec le même stem
            for csv_file in courbes_dir.rglob(f'{stem}.csv'):
                try:
                    csv_data = csv_file.read_text(encoding='utf-8')
                    break
                except Exception:
                    pass

        # Chercher un CSV dont le nom contient le stem (ex: profils_chute_pression_ensemble.csv)
        if not csv_data:
            courbes_dir = project_path / 'outputs' / 'courbes'
            for csv_file in courbes_dir.rglob('*.csv'):
                if stem in csv_file.stem:
                    try:
                        csv_data = csv_file.read_text(encoding='utf-8')
                        break
                    except Exception:
                        pass

        # --- PRIORITÉ 2 : Système de trace ---
        if not csv_data and trace_file.exists():
            try:
                with open(trace_file, 'r', encoding='utf-8') as f:
                    trace_data = json.load(f)
                    trace_entry = trace_data.get(stem)
            except Exception:
                trace_entry = None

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

        # --- PRIORITÉ 3 : Fallback étendu par pattern ---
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

            elif 'comparatif_pression' in stem:
                node_ids = sim.get('pressure_node_ids', [])
                pressures = sim.get('pressures', [])
                if node_ids and pressures:
                    header = ["ID Noeud", "Pression (m)"]
                    rows = [header] + [[nid, f"{p:.2f}"] for nid, p in zip(node_ids, pressures)]
                    csv_data = "\n".join([";".join(r) for r in rows])

            elif 'comparatif_vitesse' in stem:
                link_ids = sim.get('velocity_link_ids', [])
                velocities = sim.get('velocities', [])
                if link_ids and velocities:
                    header = ["ID Conduite", "Vitesse (m/s)"]
                    rows = [header] + [[lid, f"{v:.4f}"] for lid, v in zip(link_ids, velocities)]
                    csv_data = "\n".join([";".join(r) for r in rows])

            elif 'pdc_' in stem or 'pressure_loss' in stem or 'profil_pdc' in stem:
                # Chercher les profils PDC depuis les chemins critiques
                cpa = sim.get('critical_paths_analysis', {})
                if cpa:
                    header = ["Conduite", "Source", "Cible", "Longueur (m)", "Perte charge (m)", "Bottleneck"]
                    rows = [header]
                    for pipe_id, cp in cpa.items():
                        rows.append([
                            pipe_id,
                            str(cp.get('source', '')),
                            str(cp.get('target', '')),
                            f"{cp.get('path_length_m', 0):.1f}",
                            f"{cp.get('total_head_loss_m', 0):.2f}",
                            str(cp.get('bottleneck_pipe', ''))
                        ])
                    csv_data = "\n".join([";".join(r) for r in rows])

            elif 'statistiques' in stem or 'performance' in stem:
                stats = sim.get('node_pressure_stats', {})
                if stats:
                    header = ["ID Noeud", "Min (m)", "Max (m)", "Moyenne (m)"]
                    rows = [[nid, str(s.get('min', '')), str(s.get('max', '')), str(s.get('avg', ''))] for nid, s in sorted(stats.items())]
                    csv_data = "\n".join([";".join(r) for r in [header] + rows])

            elif 'top_noeuds' in stem or 'top_nodes' in stem or 'noeuds_critiques' in stem:
                stats = sim.get('node_pressure_stats', {})
                if stats:
                    sorted_nodes = sorted(stats.items(), key=lambda x: x[1].get('min', 999))
                    header = ["ID Noeud", "Pression Min (m)", "Pression Max (m)", "Pression Moy. (m)"]
                    rows = [header] + [[nid, f"{s.get('min',0):.2f}", f"{s.get('max',0):.2f}", f"{s.get('avg',0):.2f}"] for nid, s in sorted_nodes[:50]]
                    csv_data = "\n".join([";".join(r) for r in rows])

            elif 'equilibre' in stem or 'zones_pression' in stem:
                node_ids = sim.get('pressure_node_ids', [])
                pressures = sim.get('pressures', [])
                vel_link_ids = sim.get('velocity_link_ids', [])
                velocities = sim.get('velocities', [])
                if node_ids and pressures:
                    header = ["ID Noeud", "Pression (m)", "Vitesse (m/s)"]
                    rows = [header]
                    for i, (nid, p) in enumerate(zip(node_ids, pressures)):
                        v = velocities[i] if i < len(velocities) else ""
                        rows.append([nid, f"{p:.2f}", f"{float(v):.4f}" if v != "" else ""])
                    csv_data = "\n".join([";".join(r) for r in rows])

            elif 'croisement' in stem or 'crossing' in stem:
                crossing = analysis.get('crossing', {}).get('temporal_spatial_crossing', {})
                results_list = crossing.get('crossing_results', [])
                if results_list:
                    header = ["Heure", "Segment", "Delta P (m)", "Noeuds affectés", "Diagnostic", "Priorité"]
                    rows = [header]
                    for cr in results_list:
                        diag = cr.get('diagnosis', {})
                        rows.append([
                            f"{cr.get('hour', 0):.1f}",
                            str(cr.get('segment_id', '')),
                            f"{cr.get('segment_delta_p', 0):.2f}",
                            str(cr.get('affected_nodes_count', '')),
                            str(diag.get('diagnosis', '')),
                            str(cr.get('action_priority', ''))
                        ])
                    csv_data = "\n".join([";".join(r) for r in rows])

        if not csv_data:
            return jsonify({'success': False, 'error': 'Aucune donnée extractible pour ce fichier'}), 404

        from flask import Response
        return Response(csv_data, mimetype="text/csv", headers={"Content-disposition": f"attachment; filename={filename}"})

    except Exception as e:
        print(f"Error in export_csv_data: {e}")
        import traceback
        traceback.print_exc()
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

@app.route('/get_units/<project_id>')
def get_units(project_id):
    """Retourne les unités lues depuis le fichier INP d'un projet."""
    try:
        from core.project_manager import ensure_units_reference
        project_path = Path(f'projects/{project_id}')
        if not project_path.exists():
            return jsonify({'success': False, 'error': 'Projet non trouvé'}), 404
        payload = ensure_units_reference(project_path)
        return jsonify({'success': True, 'units': payload})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/save_units/<project_id>', methods=['POST'])
def save_units(project_id):
    """Sauvegarde les unités modifiées par l'utilisateur."""
    try:
        project_path = Path(f'projects/{project_id}')
        if not project_path.exists():
            return jsonify({'success': False, 'error': 'Projet non trouvé'}), 404
        data = request.get_json()
        units_file = project_path / 'config' / 'units_reference.json'
        if not units_file.exists():
            return jsonify({'success': False, 'error': 'Fichier unités non trouvé'}), 404
        with open(units_file, 'r', encoding='utf-8') as f:
            payload = json.load(f)
        if 'epanet' in data:
            payload['epanet'] = data['epanet']
        if 'working' in data:
            payload['working'] = data['working']
        payload['user_modified'] = True
        payload['modified_at'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(units_file, 'w', encoding='utf-8') as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        return jsonify({'success': True, 'units': payload})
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

if __name__ == '__main__':
    logger.warning("Demarrage de HydroPilot Web Dashboard")
    logger.warning("Acces : http://localhost:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)
