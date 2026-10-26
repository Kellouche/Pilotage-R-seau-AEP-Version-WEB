#!/usr/bin/env python3
"""
Routes Flask pour l'accès aux données réseau (INP) et chemins critiques (Blueprint).
Utilise core.inp_parser pour le parsing des fichiers INP.
"""

from pathlib import Path
from flask import Blueprint, jsonify

from core.inp_parser import parse_inp_file, normalize_coordinates, find_inp_file, get_network_stats
from core.critical_paths import build_critical_paths_geo, build_critical_paths_list
from core.results_manager import load_results, ResultsNotFoundError

bp_network = Blueprint('network', __name__)


@bp_network.route('/network_data/<project_id>')
def get_network_data(project_id):
    """Parser le fichier INP et retourner les données du réseau pour la carte."""
    try:
        inp_path = find_inp_file(project_id)
        if not inp_path:
            return jsonify({'error': 'Fichier INP non trouvé'}), 404

        nodes, links, coordinates = parse_inp_file(inp_path)

        # Ajouter la pression par défaut pour l'affichage web
        for node in nodes:
            if node['type'] == 'junction':
                node['pressure'] = 30.0
            elif node['type'] == 'reservoir':
                node['pressure'] = node.get('head', 0)

        normalize_coordinates(nodes, coordinates)
        stats = get_network_stats(nodes, links)

        return jsonify({
            'success': True,
            'nodes': nodes,
            'links': links,
            'coordinates': coordinates,
            'stats': stats
        })

    except Exception as e:
        return jsonify({'error': f'Erreur parsing INP: {str(e)}'}), 500


from core.auth_decorators import require_project_access, require_feature


@bp_network.route('/get_critical_paths_data/<project_id>')
@require_project_access(min_role='viewer')
@require_feature('can_use_critical_paths')
def get_critical_paths_data(project_id):
    """Retourne les données pour cartographier les chemins critiques (Réservé BET et Exploitation)."""
    try:
        data = build_critical_paths_geo(project_id)
        return jsonify({'success': True, 'paths': data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@bp_network.route('/get_critical_paths_list/<project_id>')
@require_project_access(min_role='viewer')
@require_feature('can_use_critical_paths')
def get_critical_paths_list(project_id):
    """Retourne la liste ordonnée des chemins critiques pour le sélecteur (Réservé BET et Exploitation)."""
    try:
        items = build_critical_paths_list(project_id)
        return jsonify({'success': True, 'items': items})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@bp_network.route('/simulation_results/<project_id>')
def get_simulation_results(project_id):
    """Retourne les résultats de simulation pour les graphiques de dispersion."""
    try:
        project_path = Path(f'projects/{project_id}')
        try:
            results = load_results(project_path, load_export=False)
        except ResultsNotFoundError:
            return jsonify({'success': False, 'error': 'Results not found'}), 404
        return jsonify({'success': True, 'simulation': results.get('simulation', {})})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


def register_network_routes(app):
    """Enregistre le blueprint réseau (compatibilité descendante)."""
    if 'network' not in app.blueprints:
        app.register_blueprint(bp_network)
