#!/usr/bin/env python3
"""
Routes Flask pour la simulation et les variantes.
"""

import json
import os
from pathlib import Path

from flask import jsonify, render_template, request


def register_simulation_routes(app):
    """Enregistre les routes liées à la simulation."""

    @app.route('/simulation')
    def simulation_select():
        """Page de sélection de projet pour la simulation."""
        projects = []
        projects_dir = 'projects'
        if os.path.exists(projects_dir):
            for name in os.listdir(projects_dir):
                project_path = os.path.join(projects_dir, name)
                if os.path.isdir(project_path):
                    results_file = os.path.join(project_path, 'results.json')
                    data_dir = os.path.join(project_path, 'data')
                    inp_files = [f for f in os.listdir(data_dir) if f.endswith('.inp')] if os.path.exists(data_dir) else []
                    projects.append({
                        'name': name,
                        'date': os.path.getmtime(project_path) if os.path.exists(project_path) else 0,
                        'has_results': os.path.exists(results_file),
                        'inp_file': inp_files[0] if inp_files else None
                    })
        projects.sort(key=lambda x: x['date'], reverse=True)
        return render_template('simulation_select.html', projects=projects)

    @app.route('/simulation/<project_id>')
    def simulation(project_id):
        """Page de configuration de simulation EPANET."""
        project_path = f'projects/{project_id}'
        if not os.path.exists(project_path):
            return "Projet non trouvé", 404

        from core.simulation_profiles import PROFILE_PRESETS

        return render_template(
            'simulation_v2.html',
            project_id=project_id,
            profiles=PROFILE_PRESETS
        )

    @app.route('/run_web_simulation', methods=['POST'])
    def run_web_simulation():
        """Exécute la simulation web complète avec pipeline desktop."""
        try:
            data = request.get_json()
            project_id = data.get('project_id')
            scenario = data.get('scenario', 'normal')
            config_overrides = data.get('config_overrides', {})

            project_path = f'projects/{project_id}'
            if not os.path.exists(project_path):
                return jsonify({'success': False, 'error': 'Projet non trouvé'}), 404

            inp_path = f'{project_path}/data/{os.listdir(f"{project_path}/data")[0]}'

            print(f" Lancement simulation web: {project_id} - {scenario}")

            network_stats = {"nodes": 0, "links": 0}
            try:
                from core.epanet_interface import charger_reseau
                wn = charger_reseau(inp_path)
                from core.network_inventory import collect_components
                components = collect_components(wn)
                network_stats = {
                    "nodes": len(components.get("nodes", {}).get("all", [])),
                    "links": len(components.get("links", {}).get("all", [])),
                }
            except Exception:
                pass
            
            decision_support = "indicatif"
            try:
                from core.decision_readiness import evaluate_data_readiness
                readiness = evaluate_data_readiness(project_id)
                decision_support = "décisionnel" if readiness.get("status") != "indicatif_uniquement" else "indicatif"
            except Exception:
                pass

            from core.whatsapp_notifier import notify_simulation_start
            notify_simulation_start(
                project_name=project_id,
                project_id=project_id,
                scenario=scenario,
                decision_support=decision_support,
                network_stats=network_stats,
            )

            from web_core.web_simulation_pipeline import run_web_simulation as run_pipeline

            results = run_pipeline(
                project_id=project_id,
                inp_path=inp_path,
                scenario=scenario,
                config_overrides=config_overrides
            )

            return jsonify({
                'success': True,
                'message': f'Simulation web {scenario} terminée avec succès',
                'results': results
            })

        except Exception as e:
            return jsonify({
                'success': False,
                'error': str(e)
            }), 500

    @app.route('/get_simulation_profiles')
    def get_simulation_profiles():
        """Retourne les profils de simulation disponibles (patterns EPANET)."""
        try:
            project_id = request.args.get('project_id')
            inp_path = None

            if project_id:
                inp_files = list(Path(f'projects/{project_id}/data').glob('*.inp'))
                if inp_files:
                    inp_path = str(inp_files[0])

            from core.epanet_patterns import get_available_patterns

            patterns = get_available_patterns(inp_path or '')

            profiles = {}
            for pattern_id, pattern_data in patterns.items():
                profiles[pattern_id] = {
                    'id': pattern_id,
                    'label': pattern_id.capitalize(),
                    'description': pattern_data.get('description', ''),
                    'category': pattern_data.get('category', 'inconnu'),
                    'source': pattern_data.get('source', 'defaut'),
                    'multipliers': pattern_data.get('multipliers', [1.0] * 24),
                }

            return jsonify({
                'success': True,
                'profiles': profiles,
                'count': len(profiles)
            })

        except Exception as e:
            return jsonify({
                'success': False,
                'error': str(e)
            }), 500

    @app.route('/get_simulation_scenarios')
    def get_simulation_scenarios():
        """Retourne les scénarios de simulation disponibles."""
        try:
            from core.epanet_patterns import get_available_scenarios

            scenarios = get_available_scenarios()

            scenario_list = {}
            for scenario_id, scenario_data in scenarios.items():
                scenario_list[scenario_id] = {
                    'id': scenario_id,
                    'label': scenario_id.replace('_', ' ').title(),
                    'description': scenario_data.get('description', ''),
                    'category': scenario_data.get('category', 'inconnu'),
                    'demand_factor': scenario_data.get('demand_factor', 1.0),
                    'pressure_min': scenario_data.get('pressure_min', 20.0),
                    'pressure_max': scenario_data.get('pressure_max', 70.0),
                    'velocity_min': scenario_data.get('velocity_min', 0.3),
                    'velocity_max': scenario_data.get('velocity_max', 2.0),
                    'duration_hours': scenario_data.get('duration_hours', 24),
                }

            return jsonify({
                'success': True,
                'scenarios': scenario_list,
                'count': len(scenario_list)
            })

        except Exception as e:
            return jsonify({
                'success': False,
                'error': str(e)
            }), 500

    @app.route('/get_time_variations')
    def get_time_variations():
        """Retourne les variations temporelles disponibles."""
        try:
            from core.epanet_patterns import get_time_variations, get_default_time_variation

            variations = get_time_variations()
            default_var = get_default_time_variation()

            variation_list = {}
            for var_id, var_data in variations.items():
                variation_list[var_id] = {
                    'id': var_id,
                    'label': var_data.get('label', var_id),
                    'hours': var_data.get('hours', 24),
                    'is_default': var_data.get('default', False),
                }

            return jsonify({
                'success': True,
                'variations': variation_list,
                'default': default_var,
                'count': len(variation_list)
            })

        except Exception as e:
            return jsonify({
                'success': False,
                'error': str(e)
            }), 500

    @app.route('/apply_variant', methods=['POST'])
    def apply_variant():
        """Applique une variante hydraulique."""
        try:
            data = request.get_json()
            project_id = data.get('project_id')
            variant_key = data.get('variant_key')

            print(f"🔧 Application variante {variant_key} pour {project_id}")

            from core.results_manager import load_results, write_split_results
            project_path = Path(f'projects/{project_id}')
            results = load_results(project_path, load_export=False)

            if 'variants' in results:
                results['variants']['selected'] = variant_key

                write_split_results(project_path, results, write_export=False)

            return jsonify({
                'success': True,
                'message': f'Variante {variant_key} appliquée avec succès',
                'variant': results['variants']['variants'][int(variant_key.replace('variant_', '')) - 1] if variant_key.startswith('variant_') else None
            })

        except Exception as e:
            return jsonify({
                'success': False,
                'error': str(e)
            }), 500
