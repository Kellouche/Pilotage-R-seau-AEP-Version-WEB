#!/usr/bin/env python3
"""
Routes Flask génériques et redirections legacy (Blueprint).
"""

from flask import Blueprint, jsonify, redirect, render_template, url_for
from flask_login import current_user

bp_misc = Blueprint('misc', __name__)


@bp_misc.route('/favicon.ico')
def favicon():
    return '', 204


@bp_misc.route('/')
def index():
    """Page d'accueil : vitrine SaaS publique pour les visiteurs, redirection vers /projects pour les membres connectés."""
    if current_user.is_authenticated:
        return redirect(url_for('projects.list_projects'))
    return render_template('landing.html')


@bp_misc.route('/pricing')
@bp_misc.route('/tarifs')
def pricing():
    """Page commerciale : Objectifs métier et grille des tarifs en Dinars Algériens (DA)."""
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
