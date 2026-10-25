#!/usr/bin/env python3
"""
Routes Flask pour la gestion des unités (Blueprint).
"""

import json
from datetime import datetime
from pathlib import Path

from flask import Blueprint, jsonify, request

bp_units = Blueprint('units', __name__)


@bp_units.route('/get_units/<project_id>')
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


@bp_units.route('/save_units/<project_id>', methods=['POST'])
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


def register_units_routes(app):
    """Enregistre le blueprint des unités (compatibilité descendante)."""
    if 'units' not in app.blueprints:
        app.register_blueprint(bp_units)
