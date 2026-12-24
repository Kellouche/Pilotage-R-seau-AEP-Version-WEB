#!/usr/bin/env python3
"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-24
Objet : Routes Flask génériques, sondes /health et /ready, redirections historiques (Blueprint).
"""

import logging
from datetime import datetime, timezone

from flask import Blueprint, abort, current_app, jsonify, redirect, render_template, url_for
from flask_login import current_user
from sqlalchemy import text

from core.database import get_db_session
from core.storage import get_storage

bp_misc = Blueprint('misc', __name__)
logger = logging.getLogger(__name__)


@bp_misc.route('/health')
def health():
    """Liveness probe : vérifie que le process web tourne et répond."""
    return jsonify({
        'status': 'healthy',
        'service': 'hydropilot',
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }), 200


@bp_misc.route('/ready')
def ready():
    """Readiness probe : interroge la base de données et le stockage. Adresse publique : l'erreur exacte
    (hôte, compte, nom du compartiment) va dans le journal, jamais dans la réponse."""
    checks = {'database': 'unknown', 'storage': 'unknown'}
    is_ready = True

    # 1. Test Base de données
    try:
        with get_db_session() as session:
            session.execute(text("SELECT 1"))
            checks['database'] = 'connected'
    except Exception as e:
        logger.error("Sonde /ready, base de données : %s", e)
        checks['database'] = 'unavailable'
        is_ready = False

    # 2. Test Stockage
    try:
        storage = get_storage()
        storage.verifier()
        checks['storage'] = storage.__class__.__name__
    except Exception as e:
        logger.error("Sonde /ready, stockage : %s", e)
        checks['storage'] = 'unavailable'
        is_ready = False

    status_code = 200 if is_ready else 503
    return jsonify({
        'status': 'ready' if is_ready else 'degraded',
        'checks': checks,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }), status_code


@bp_misc.route('/favicon.ico')
def favicon():
    return '', 204


@bp_misc.route('/design')
def design_system():
    """Référentiel visuel du design system (développement et test uniquement ; 404 ailleurs)."""
    if current_app.config.get('ENVIRONMENT') not in ('development', 'testing'):
        abort(404)
    return render_template('design/styleguide.html')


@bp_misc.route('/')
def index():
    """Page d'accueil : vitrine SaaS publique pour les visiteurs, redirection vers /admin/subscribers pour le superadmin et /projects pour les membres."""
    if current_user.is_authenticated:
        if getattr(current_user, "is_superadmin", False):
            return redirect(url_for('admin.cockpit'))
        return redirect(url_for('projects.list_projects'))
    return render_template('landing.html')


@bp_misc.route('/pricing')
@bp_misc.route('/tarifs')
def pricing():
    """Page commerciale : Objectifs métier et grille des tarifs en Dinars Algériens (DA)."""
    if not current_user.is_authenticated:
        return redirect(url_for('misc.index') + '#tarifs')
    return render_template('pricing.html')


@bp_misc.route('/desktop_dashboard/<project_id>')
def desktop_dashboard(project_id):
    """Route desktop désactivée: redirection vers le dashboard web."""
    try:
        return redirect(url_for('report.dashboard', project_id=project_id))
    except Exception:
        return redirect(url_for('dashboard', project_id=project_id))


@bp_misc.route('/run_desktop_analysis', methods=['POST'])
def run_desktop_analysis():
    """Endpoint desktop désactivé dans la version web."""
    return jsonify({
        'success': False,
        'error': 'La version Desktop est désactivée. Utilisez les endpoints web.'
    }), 410


@bp_misc.route('/desktop_workflow_dashboard/<project_id>')
def desktop_workflow_dashboard(project_id):
    """Route workflow desktop désactivée: redirection vers le dashboard web."""
    try:
        return redirect(url_for('report.dashboard', project_id=project_id))
    except Exception:
        return redirect(url_for('dashboard', project_id=project_id))


@bp_misc.route('/run_desktop_workflow/<project_id>', methods=['POST'])
def run_desktop_workflow(project_id):
    """Endpoint workflow desktop désactivé dans la version web."""
    return jsonify({
        'success': False,
        'error': 'La version Desktop est désactivée. Utilisez le workflow web.'
    }), 410


@bp_misc.route('/get_workflow_status/<project_id>')
def get_workflow_status(project_id):
    """Endpoint workflow desktop désactivé dans la version web."""
    return jsonify({
        'success': False,
        'error': 'La version Desktop est désactivée. Endpoint non disponible.'
    }), 410


@bp_misc.route('/migration_dashboard/<project_id>')
def migration_dashboard(project_id):
    """Route migration désactivée: redirection vers le dashboard web."""
    try:
        return redirect(url_for('report.dashboard', project_id=project_id))
    except Exception:
        return redirect(url_for('dashboard', project_id=project_id))


def register_misc_routes(app):
    """Enregistre le blueprint des routes misc (compatibilité descendante)."""
    if 'misc' not in app.blueprints:
        app.register_blueprint(bp_misc)
