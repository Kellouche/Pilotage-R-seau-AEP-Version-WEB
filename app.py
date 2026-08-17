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
    level=logging.INFO,
    format='%(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger()
logger.setLevel(logging.INFO)

def log_error(msg):     logger.error(msg)
def log_warning(msg):   logger.warning(msg)  
def log_info(msg):      logger.info(msg)
def log_debug(msg):     logger.debug(msg)

import re

class StreamToLogger:
    def __init__(self, default_level, prefix=""):
        self.logger = logging.getLogger()
        self.default_level = default_level
        self.prefix = prefix
    
    def _detect_level(self, message):
        """Detect and remove log level prefix like [ERROR], [WARN], [INFO], [DEBUG]"""
        msg = message.decode('utf-8') if isinstance(message, bytes) else str(message)
        
        match = re.match(r'^(\[(?:ERROR|WARN|DEBUG|INFO)\])?\s*(.*)$', msg)
        if match:
            prefix_match = match.group(1)
            if prefix_match:
                level = prefix_match.strip("[]").upper()
                level_map = {"ERROR": logging.ERROR, "WARN": logging.WARNING, "DEBUG": logging.DEBUG, "INFO": logging.INFO}
                return level_map.get(level, self.default_level), match.group(2)
        
        return self.default_level, msg.strip()
    
    def write(self, message):
        msg = message.decode('utf-8') if isinstance(message, bytes) else str(message)
        if msg.strip():
            level, clean_msg = self._detect_level(message)
            self.logger.log(level, clean_msg)
    def flush(self):
        pass

sys.stdout = StreamToLogger(logging.INFO, "")
sys.stderr = StreamToLogger(logging.WARNING, "")

logging.getLogger('werkzeug').setLevel(logging.ERROR)
logging.getLogger('werkzeug').disabled = True

from flask import Flask, jsonify

from core.inp_parser import load_network
from core.critical_paths import find_critical_paths, build_critical_paths_geo, build_critical_paths_list
from core.results_manager import load_results, ResultsNotFoundError
from pathlib import Path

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


@app.route('/simulation_results/<project_id>')
def get_simulation_results(project_id):
    """Return simulation results for scatter plot."""
    try:
        project_path = Path(f'projects/{project_id}')
        try:
            results = load_results(project_path, load_export=False)
        except ResultsNotFoundError:
            return jsonify({'success': False, 'error': 'Results not found'}), 404
        return jsonify({'success': True, 'simulation': results.get('simulation', {})})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


if __name__ == '__main__':
    logger.info("Demarrage de HydroPilot Web Dashboard")
    logger.info("Acces : http://localhost:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)
