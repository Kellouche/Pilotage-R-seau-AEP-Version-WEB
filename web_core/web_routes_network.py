#!/usr/bin/env python3
"""
Routes Flask pour l'accès aux données réseau (INP).
Utilise core.inp_parser pour le parsing des fichiers INP.
"""

import os

from flask import jsonify

from core.inp_parser import parse_inp_file, normalize_coordinates, find_inp_file, get_network_stats


def register_network_routes(app):
    """Enregistre les routes réseau."""

    @app.route('/network_data/<project_id>')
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
            return jsonify({'success': False, 'error': f'Erreur parsing INP: {str(e)}'}), 500
