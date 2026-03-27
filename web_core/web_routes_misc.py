#!/usr/bin/env python3
"""
Routes Flask génériques et redirections legacy.
"""

from flask import jsonify, redirect, render_template, url_for


def register_misc_routes(app):
    """Enregistre les routes génériques."""

    @app.route('/favicon.ico')
    def favicon():
        return '', 204

    @app.route('/')
    def index():
        """Page d'accueil avec upload de fichier."""
        return render_template('index.html')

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
