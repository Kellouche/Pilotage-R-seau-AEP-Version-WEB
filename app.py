#!/usr/bin/env python3
"""
HydroPilot Web Dashboard
Interface web pour l'analyse hydraulique des réseaux AEP

Point d'entrée Flask assemblant tous les modules de routes.
"""

import logging
import sys
import os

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

from flask import Flask, jsonify

# Re-export pour compatibilité avec les tests existants
from core.inp_parser import load_network
from core.critical_paths import find_critical_paths, build_critical_paths_geo, build_critical_paths_list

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

# Servir les fichiers statiques des projets (uniquement pour les paths avec /)
@app.route('/projects/<project_id>/<path:filename>')
def serve_project_file(project_id, filename):
    """Servir les fichiers depuis le dossier projects/"""
    from flask import send_from_directory
    return send_from_directory(f'projects/{project_id}', filename)

# ---------------------------------------------------------------------------
# Enregistrement des routes depuis les modules web_core
# ---------------------------------------------------------------------------

from web_core.web_routes_workflow import register_workflow_routes
from web_core.web_routes_report import register_report_routes
from web_core.web_routes_outputs import register_outputs_routes
from web_core.web_routes_misc import register_misc_routes
from web_core.web_routes_network import register_network_routes
from web_core.web_routes_projects import register_project_routes
from web_core.web_routes_simulation import register_simulation_routes
from web_core.web_routes_export import register_export_routes
from web_core.web_routes_units import register_units_routes

register_workflow_routes(app)
register_report_routes(app)
register_outputs_routes(app)
register_misc_routes(app)
register_network_routes(app)
register_project_routes(app)
register_simulation_routes(app)
register_export_routes(app)
register_units_routes(app)

# ---------------------------------------------------------------------------
# Routes des chemins critiques (logique dans core/critical_paths.py)
# ---------------------------------------------------------------------------

@app.route('/get_critical_paths_data/<project_id>')
def get_critical_paths_data(project_id):
    """Return data for mapping critical paths."""
    try:
        data = build_critical_paths_geo(project_id)
        return jsonify({'success': True, 'paths': data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/get_critical_paths_list/<project_id>')
def get_critical_paths_list(project_id):
    """Return prioritized list of critical paths for dropdown."""
    try:
        items = build_critical_paths_list(project_id)
        return jsonify({'success': True, 'items': items})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


if __name__ == '__main__':
    logger.warning("Demarrage de HydroPilot Web Dashboard")
    logger.warning("Acces : http://localhost:5000")
    app.run(debug=False, host='0.0.0.0', port=5000  )
