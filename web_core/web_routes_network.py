#!/usr/bin/env python3
"""
Routes Flask pour l'accès aux données réseau (INP).
"""

import os

from flask import jsonify


def register_network_routes(app):
    """Enregistre les routes réseau."""

    @app.route('/network_data/<project_id>')
    def get_network_data(project_id):
        """Parser le fichier INP et retourner les données du réseau pour la carte."""
        try:
            project_path = f'projects/{project_id}'
            data_dir = f'{project_path}/data'

            inp_files = [f for f in os.listdir(data_dir) if f.endswith('.inp') and 'temp' not in f and 'future' not in f]
            if not inp_files:
                return jsonify({'error': 'Fichier INP non trouvé'}), 404

            inp_file = inp_files[0]
            inp_path = f'{data_dir}/{inp_file}'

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
                                'type': 'junction',
                                'pressure': 30.0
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

                            for node in nodes:
                                if node['id'] == node_id:
                                    node['x'] = x
                                    node['y'] = y
                                    break

            if len(coordinates) == 0:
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

            else:
                all_x = [n['x'] for n in nodes if n['x'] > 0]
                all_y = [n['y'] for n in nodes if n['y'] > 0]

                if all_x and all_y:
                    min_x, max_x = min(all_x), max(all_x)
                    min_y, max_y = min(all_y), max(all_y)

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
