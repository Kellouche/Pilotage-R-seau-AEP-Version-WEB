#!/usr/bin/env python3
"""
Routes Flask pour la gestion des outputs (cartes, courbes, rapports).
"""

import io
import os
import zipfile
from pathlib import Path

from flask import jsonify, render_template, send_file, send_from_directory
import threading

output_generation_lock = threading.Lock()

def register_outputs_routes(app):
    """Enregistre les routes d'accès aux outputs."""

    @app.route('/static/curves/<project_id>/<filename>')
    def serve_curve(project_id, filename):
        """Servir les fichiers de courbes générés."""
        try:
            project_path = f'projects/{project_id}'
            curves_dir = f'{project_path}/outputs/courbes/pression_vitesse'
            file_path = f'{curves_dir}/{filename}'

            if os.path.exists(file_path):
                return send_file(file_path)
            return "Fichier non trouvé", 404

        except Exception as e:
            return str(e), 500

    @app.route('/download_curves/<project_id>')
    def download_curves(project_id):
        """Télécharger tous les fichiers de courbes générés."""
        try:
            project_path = f'projects/{project_id}'
            curves_dir = f'{project_path}/outputs/courbes/pression_vitesse'

            if not os.path.exists(curves_dir):
                return "Aucune courbe disponible", 404

            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                for root, dirs, files in os.walk(curves_dir):
                    for file in files:
                        file_path = os.path.join(root, file)
                        zip_file.write(file_path, file)

            zip_buffer.seek(0)

            return send_file(
                zip_buffer,
                mimetype='application/zip',
                as_attachment=True,
                download_name=f'courbes_{project_id}.zip'
            )

        except Exception as e:
            return str(e), 500

    @app.route('/download_maps/<project_id>')
    def download_maps(project_id):
        """Télécharger tous les fichiers de cartes générés."""
        try:
            project_path = f'projects/{project_id}'
            maps_dir = f'{project_path}/outputs/cartes'

            if not os.path.exists(maps_dir):
                return "Aucune carte disponible", 404

            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                for root, dirs, files in os.walk(maps_dir):
                    for file in files:
                        file_path = os.path.join(root, file)
                        zip_file.write(file_path, file)

            zip_buffer.seek(0)

            return send_file(
                zip_buffer,
                mimetype='application/zip',
                as_attachment=True,
                download_name=f'cartes_{project_id}.zip'
            )

        except Exception as e:
            return str(e), 500

    @app.route('/projects/<project_id>/outputs/<path:filename>')
    def serve_project_outputs(project_id, filename):
        """Servir les fichiers de outputs d'un projet (cartes, courbes, etc.)."""
        try:
            project_path = f'projects/{project_id}'
            file_path = f'{project_path}/outputs/{filename}'

            if os.path.exists(file_path):
                return send_file(file_path)
            return "Fichier non trouvé", 404

        except Exception as e:
            return str(e), 500

    @app.route('/outputs/<project_id>/<path:filename>')
    def serve_outputs(project_id, filename):
        """Sert les fichiers outputs (cartes, courbes, rapports)."""
        try:
            outputs_path = f'projects/{project_id}/outputs'
            full_path = os.path.join(outputs_path, filename)
            print(f"[DEBUG] serve_outputs: project_id={project_id}, filename={filename}, full_path={full_path}")
            print(f"[DEBUG] Path exists: {os.path.exists(full_path)}")
            if not os.path.exists(outputs_path):
                return "Dossier outputs non trouvé", 404
            if not os.path.exists(full_path):
                return f"Fichier non trouvé: {filename}", 404

            return send_from_directory(outputs_path, filename)
        except Exception as e:
            return f"Erreur: {str(e)}", 500

    @app.route('/get_outputs_list/<project_id>')
    def get_outputs_list(project_id):
        """Retourne la liste des fichiers outputs disponibles."""
        try:
            outputs_path = Path(f'projects/{project_id}/outputs')

            if not outputs_path.exists():
                return jsonify({'cartes': [], 'courbes': [], 'rapports': [], 'logs': []})

            result = {'cartes': [], 'courbes': [], 'rapports': [], 'logs': []}
            
            # Get all PNG files recursively from outputs directory
            if outputs_path.exists():
                for img_file in outputs_path.rglob('*.png'):
                    rel_path = img_file.relative_to(outputs_path)
                    folder_name = rel_path.parts[0] if rel_path.parts else 'autres'
                    file_ext = img_file.suffix.lower()
                    
                    # Determine category based on folder
                    if folder_name in ['cartes', 'courbes']:
                        category = folder_name
                    else:
                        category = 'courbes'  # Default to courbes for subfolders
                    
                    is_image = file_ext in ['.png', '.jpg', '.jpeg', '.svg']
                    mtime = int(img_file.stat().st_mtime)
                    # Path relative to outputs folder, e.g., "cartes/carte_reseau.png"
                    rel_path_str = str(rel_path).replace('\\', '/')
                    file_entry = {
                        'name': img_file.stem.replace('_', ' ').title(),
                        'path': rel_path_str,
                        'category': category,
                        'type': 'image' if is_image else 'document',
                        # URL format: /outputs/PROJECT_ID/cartes/carte_reseau.png
                        'url': f'/outputs/{project_id}/{rel_path_str}?v={mtime}',
                        'size': img_file.stat().st_size
                    }
                    
                    # Add to appropriate category
                    if category in result:
                        result[category].append(file_entry)
                    else:
                        result['courbes'].append(file_entry)
            
            # Rapports et logs
            for category in ['rapports', 'logs']:
                category_path = outputs_path / category
                if category_path.exists():
                    for file in category_path.rglob('*'):
                        if file.is_file():
                            rel_path = file.relative_to(outputs_path)
                            mtime = int(file.stat().st_mtime)
                            result[category].append({
                                'name': file.stem.replace('_', ' ').title(),
                                'path': str(rel_path).replace('\\', '/'),
                                'category': category,
                                'type': 'document',
                                'url': f'/outputs/{project_id}/{str(rel_path).replace(chr(92), "/")}?v={mtime}',
                                'size': file.stat().st_size
                            })

            return jsonify(result)

        except Exception as e:
            return jsonify({'cartes': [], 'courbes': [], 'rapports': [], 'logs': [], 'error': str(e)})

    @app.route('/generate_pressure_loss_profiles/<project_id>')
    def generate_pressure_loss_profiles(project_id):
        """Génère les profils de pertes de charge (PDC) pour un projet."""
        try:
            from core.pressure_loss_profiles import generate_all_pressure_loss_profiles

            project_path = Path(f'projects/{project_id}')
            if not project_path.exists():
                return jsonify({'error': 'Projet non trouvé'}), 404

            output_dir = project_path / 'outputs' / 'courbes' / 'pression_vitesse'
            generated = generate_all_pressure_loss_profiles(
                project_path,
                output_dir=output_dir,
                max_profiles=5,
                show_pressure=True,
                show_segments=True,
            )

            files_info = []
            for f in generated:
                rel_path = f.relative_to(project_path / 'outputs')
                files_info.append({
                    'name': f.stem.replace('_', ' ').title(),
                    'path': str(rel_path).replace('\\', '/'),
                    'url': f'/outputs/{project_id}/{str(rel_path).replace(chr(92), "/")}',
                    'size': f.stat().st_size,
                })

            return jsonify({
                'success': True,
                'count': len(generated),
                'files': files_info,
            })

        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/get_pressure_loss_data/<project_id>')
    def get_pressure_loss_data(project_id):
        """Retourne les données de profils PDC pour un projet (JSON)."""
        try:
            from core.pressure_loss_profiles import load_profiles_from_csv

            project_path = Path(f'projects/{project_id}')
            csv_dir = project_path / 'outputs' / 'courbes' / 'pression_vitesse'

            if not csv_dir.exists():
                return jsonify({'error': 'Aucune donnée de profil disponible'}), 404

            all_data = {}
            for csv_file in sorted(csv_dir.glob('profils_chute_pression*.csv')):
                try:
                    data = load_profiles_from_csv(csv_file)
                    if data['profile_count'] > 0:
                        key = csv_file.stem
                        # Simplifier pour le JSON
                        sources_summary = {}
                        for src, profiles in data['sources'].items():
                            sources_summary[src] = [
                                {
                                    'cible': p['cible'],
                                    'max_chute': round(p['max_chute'], 3),
                                    'longueur_km': round(p['longueur_km'], 3),
                                    'taux_m_km': round(p['max_chute'] / p['longueur_km'], 2) if p['longueur_km'] > 0 else 0,
                                    'n_points': len(p['rows']),
                                    'rows': [
                                        {
                                            'noeud': r['noeud'],
                                            'segment': r['segment'],
                                            'distance_km': round(r['distance_km'], 3),
                                            'pression_m': round(r['pression_m'], 3),
                                            'chute_pression_m': round(r['chute_pression_m'], 3),
                                        }
                                        for r in p['rows']
                                    ],
                                }
                                for p in profiles
                            ]
                        all_data[key] = {
                            'scenario': data['scenario'],
                            'profile_count': data['profile_count'],
                            'sources': sources_summary,
                        }
                except Exception:
                    continue

            return jsonify(all_data)

        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/outputs_viewer/<project_id>')
    def outputs_viewer(project_id):
        """Visualiseur des outputs (cartes, courbes, rapports)."""
        project_path = f'projects/{project_id}'
        if not os.path.exists(project_path):
            return "Projet non trouvé", 404

        return render_template('outputs_viewer.html', project_id=project_id)

    # -----------------------------------------------------------------------
    # Routes data_csv/ — données brutes reproductibles sous Excel
    # -----------------------------------------------------------------------

    @app.route('/get_data_csv_list/<project_id>')
    def get_data_csv_list(project_id):
        """
        Retourne la liste des fichiers CSV bruts disponibles dans data_csv/.

        Chaque entrée contient :
          - name       : nom du fichier
          - url        : URL de téléchargement direct
          - size_kb    : taille en Ko
          - curve_type : type de courbe extrait des métadonnées du fichier
        """
        try:
            data_csv_dir = Path(f'projects/{project_id}/data_csv')
            if not data_csv_dir.exists():
                return jsonify({'success': True, 'files': [], 'count': 0})

            files_info = []
            for csv_file in sorted(data_csv_dir.glob('*.csv')):
                curve_type = ''
                try:
                    with csv_file.open('r', encoding='utf-8-sig') as fh:
                        for line in fh:
                            line = line.strip()
                            if line.startswith('# Type de courbe :'):
                                curve_type = line.split(':', 1)[-1].strip()
                                break
                            if not line.startswith('#') and line:
                                break
                except Exception:
                    pass

                files_info.append({
                    'name': csv_file.name,
                    'url': f'/data_csv/{project_id}/{csv_file.name}',
                    'size_kb': round(csv_file.stat().st_size / 1024, 1),
                    'curve_type': curve_type or csv_file.stem.replace('_', ' ').title(),
                })

            # Lire l'index JSON si présent
            index_path = data_csv_dir / 'index_data_csv.json'
            index_data = {}
            if index_path.exists():
                try:
                    import json
                    index_data = json.loads(index_path.read_text(encoding='utf-8'))
                except Exception:
                    pass

            return jsonify({
                'success': True,
                'files': files_info,
                'count': len(files_info),
                'folder': f'projects/{project_id}/data_csv',
                'index': index_data,
            })

        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 500

    @app.route('/data_csv/<project_id>/<filename>')
    def serve_data_csv(project_id, filename):
        """Télécharge un fichier CSV brut depuis data_csv/."""
        try:
            data_csv_dir = Path(f'projects/{project_id}/data_csv')
            file_path = data_csv_dir / filename
            if not file_path.exists() or not file_path.is_file():
                return 'Fichier CSV non trouvé', 404
            # Sécurité : s'assurer que le fichier est bien dans data_csv/
            if data_csv_dir not in file_path.parents and file_path.parent != data_csv_dir:
                return 'Accès refusé', 403
            return send_file(
                str(file_path),
                mimetype='text/csv; charset=utf-8',
                as_attachment=True,
                download_name=filename,
            )
        except Exception as e:
            return str(e), 500

    @app.route('/download_data_csv/<project_id>')
    def download_data_csv(project_id):
        """
        Télécharge tous les fichiers data_csv/ d'un projet dans une archive ZIP.
        Utile pour ouvrir l'ensemble des données brutes dans Excel.
        """
        try:
            data_csv_dir = Path(f'projects/{project_id}/data_csv')
            if not data_csv_dir.exists():
                return 'Aucune donnée CSV disponible pour ce projet', 404

            csv_files = list(data_csv_dir.glob('*.csv'))
            if not csv_files:
                return 'Aucun fichier CSV trouvé dans data_csv/', 404

            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
                for csv_file in sorted(csv_files):
                    zf.write(str(csv_file), csv_file.name)

            zip_buffer.seek(0)
            return send_file(
                zip_buffer,
                mimetype='application/zip',
                as_attachment=True,
                download_name=f'data_csv_{project_id}.zip',
            )

        except Exception as e:
            return str(e), 500

    @app.route('/generate_map/<project_id>')
    def generate_map(project_id):
        """Générer la carte du réseau à la demande."""
        try:
            with output_generation_lock:
                from core.network_map import export_non_conformity_map
                from core.epanet_interface import charger_reseau
                
                project_path = Path('projects') / project_id
                inp_path = list(project_path.glob('data/*.inp'))[0]
                
                results_path = project_path / 'results.json'
                if not results_path.exists():
                    return jsonify({'success': False, 'error': 'Résultats de simulation non trouvés'}), 404
                
                import json
                with open(results_path, 'r', encoding='utf-8') as f:
                    results = json.load(f)
                
                # Try desktop_result.final_analysis first, then simulation.final_analysis
                desktop_result = results.get('desktop_result', {})
                final_analysis = desktop_result.get('final_analysis', {})
                if not final_analysis:
                    sim_data = results.get('simulation', {})
                    final_analysis = sim_data.get('final_analysis', {})
                
                node_non_conformity = final_analysis.get('node_non_conformity', [])
                
                output_path = project_path / 'outputs' / 'cartes' / 'carte_reseau.png'
                output_path.parent.mkdir(parents=True, exist_ok=True)
                
                map_path = export_non_conformity_map(
                    inp_path=str(inp_path),
                    node_non_conformity=node_non_conformity,
                    output_path=str(output_path),
                    title="Carte de non-conformité pression",
                    export_profile="MINIMAL",
                )
                
                return jsonify({
                    'success': True,
                    'map_url': f'/outputs/{project_id}/cartes/carte_reseau.png',
                })
            
        except Exception as e:
            import traceback
            return jsonify({'success': False, 'error': str(e), 'trace': traceback.format_exc()}), 500

    @app.route('/generate_curves/<project_id>')
    def generate_curves(project_id):
        """Générer les courbes de performance à la demande."""
        try:
            with output_generation_lock:
                from core.performance_curves import export_pressure_velocity_curves
                
                project_path = Path('projects') / project_id
                inp_path = list(project_path.glob('data/*.inp'))[0]
                
                results_path = project_path / 'results.json'
                if not results_path.exists():
                    return jsonify({'success': False, 'error': 'Résultats de simulation non trouvés'}), 404
                
                import json
                with open(results_path, 'r', encoding='utf-8') as f:
                    results = json.load(f)
                
                sim_data = results.get('simulation', {})
                config = results.get('config', {})
                
                output_dir = project_path / 'outputs' / 'courbes' / 'pression_vitesse'
                output_dir.mkdir(parents=True, exist_ok=True)
                
                curves_summary = export_pressure_velocity_curves(
                    inp_path=str(inp_path),
                    pump_id=config.get('pump_id'),
                    mode_pompe=config.get('mode_pompe', 'speed'),
                    consigne=config.get('consigne', 1.0),
                    scenario_name=config.get('scenario', 'normal'),
                    seuil_min=config.get('seuil', 15.0),
                    seuil_max=config.get('seuil_max', 50.0),
                    seuil_vitesse_min=config.get('seuil_vitesse_min', 0.3),
                    seuil_vitesse_max=config.get('seuil_vitesse_max', 2.0),
                    output_dir=str(output_dir),
                    time_step_s=config.get('time_step_s', 0),
                )
                
                return jsonify({
                    'success': True,
                    'curves_dir': f'/outputs/{project_id}/courbes/pression_vitesse',
                })
            
        except Exception as e:
            import traceback
            return jsonify({'success': False, 'error': str(e), 'trace': traceback.format_exc()}), 500

    @app.route('/outputs/cartes/<project_id>')
    def check_cartes_exists(project_id):
        """Vérifier si les cartes existent."""
        project_path = Path('projects') / project_id
        cartes_dir = project_path / 'outputs' / 'cartes'
        if cartes_dir.exists() and any(cartes_dir.glob('*.png')):
            return '', 200
        return '', 404

    @app.route('/outputs/courbes/<project_id>')
    def check_courbes_exists(project_id):
        """Vérifier si les courbes existent."""
        project_path = Path('projects') / project_id
        courbes_dir = project_path / 'outputs' / 'courbes' / 'pression_vitesse'
        if courbes_dir.exists() and any(courbes_dir.glob('*.png')):
            return '', 200
        return '', 404
