#!/usr/bin/env python3
"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-26
Objet : Routes Flask des données réseau (INP) et des chemins critiques (Blueprint).
        /network_data est cloisonnée par organisation (require_project_access) et ne fabrique
        plus de pressions : elle expose seulement la géométrie lue dans le .inp.
        Utilise core.inp_parser pour le parsing des fichiers INP.
"""

import logging
from pathlib import Path
from flask import Blueprint, jsonify

from core.erreurs_publiques import detail_public
from core.inp_parser import parse_inp_file, normalize_coordinates, find_inp_file, get_network_stats, formule_perte, unites_modele
from core.critical_paths import build_critical_paths_geo, build_critical_paths_list
from core.results_manager import load_results, ResultsNotFoundError
from core.auth_decorators import resolve_actor, require_feature, require_project_access
from core.pression_vapeur import seuil_du_modele
from core.project_manager_saas import get_project_manager_saas

logger = logging.getLogger(__name__)

bp_network = Blueprint('network', __name__)


@bp_network.route('/network_data/<project_id>')
@require_project_access(min_role='viewer')
def get_network_data(project_id):
    """Parser le fichier INP et retourner les données du réseau pour la carte."""
    try:
        actor, org, role = resolve_actor()
        inp_path = find_inp_file(project_id)

        # Si pas trouvé en filesystem et org présente, essayer ArtifactStore
        temp_inp_path = None
        if not inp_path and org:
            project_manager = get_project_manager_saas()
            try:
                # Chercher le fichier INP dans ArtifactStore
                artifact_keys = project_manager.list_project_artifacts(
                    org_id=str(org.id),
                    project_id=project_id,
                    prefix="data/",
                )
                inp_keys = [k for k in artifact_keys if k.endswith('.inp')]
                if inp_keys:
                    # Télécharger temporairement pour parsing
                    import tempfile
                    inp_bytes = project_manager.get_project_artifact(
                        org_id=str(org.id),
                        project_id=project_id,
                        artifact_path=inp_keys[0],
                    )
                    with tempfile.NamedTemporaryFile(mode='wb', suffix='.inp', delete=False) as tmp:
                        tmp.write(inp_bytes)
                        temp_inp_path = Path(tmp.name)
                        inp_path = temp_inp_path
            except Exception as e:
                logger.warning(f"Récupération INP depuis ArtifactStore échouée: {e}")

        if not inp_path:
            return jsonify({'error': 'Fichier INP non trouvé'}), 404

        nodes, links, coordinates = parse_inp_file(inp_path)

        normalize_coordinates(nodes, coordinates)
        stats = get_network_stats(nodes, links)
        unite_modele, unites_us = unites_modele(inp_path)
        vapeur = seuil_du_modele(inp_path)
        formule = formule_perte(inp_path)

        # Nettoyer le fichier temporaire si créé
        if temp_inp_path and temp_inp_path.exists():
            try:
                temp_inp_path.unlink()
            except Exception:
                pass

        return jsonify({
            'success': True,
            'nodes': nodes,
            'links': links,
            'coordinates': coordinates,
            'stats': stats,
            'unites_modele': unite_modele,
            'unites_us': unites_us,
            'formule_perte': formule,
            'pression_vapeur_m': vapeur,
        })

    except Exception as e:
        # Nettoyer le fichier temporaire en cas d'erreur
        if 'temp_inp_path' in locals() and temp_inp_path and temp_inp_path.exists():
            try:
                temp_inp_path.unlink()
            except Exception:
                pass
        return jsonify({'error': f'Erreur parsing INP: {detail_public(e)}'}), 500


@bp_network.route('/get_critical_paths_data/<project_id>')
@require_project_access(min_role='viewer')
@require_feature('can_use_critical_paths')
def get_critical_paths_data(project_id):
    """Retourne les données pour cartographier les chemins critiques (Réservé BET et Exploitation)."""
    try:
        data = build_critical_paths_geo(project_id)
        return jsonify({'success': True, 'paths': data})
    except Exception as e:
        return jsonify({'success': False, 'error': detail_public(e)}), 500


@bp_network.route('/get_critical_paths_list/<project_id>')
@require_project_access(min_role='viewer')
@require_feature('can_use_critical_paths')
def get_critical_paths_list(project_id):
    """Retourne la liste ordonnée des chemins critiques pour le sélecteur (Réservé BET et Exploitation)."""
    try:
        items = build_critical_paths_list(project_id)
        return jsonify({'success': True, 'items': items})
    except Exception as e:
        return jsonify({'success': False, 'error': detail_public(e)}), 500


@bp_network.route('/simulation_results/<project_id>')
def get_simulation_results(project_id):
    """Retourne les résultats de simulation pour les graphiques de dispersion."""
    try:
        actor, org, role = resolve_actor()

        # Essayer ArtifactStore si organisation présente
        if org:
            from core.results_manager_saas import get_results_manager_saas
            results_manager = get_results_manager_saas()
            try:
                results = results_manager.load_results(
                    org_id=str(org.id),
                    project_id=project_id,
                    load_export=False,
                )
                return jsonify({'success': True, 'simulation': results.get('simulation', {})})
            except ResultsNotFoundError:
                # Fallback vers filesystem local
                pass

        # Fallback rétro-compatible filesystem
        project_path = Path(f'projects/{project_id}')
        try:
            results = load_results(project_path, load_export=False)
        except ResultsNotFoundError:
            return jsonify({'success': False, 'error': 'Results not found'}), 404
        return jsonify({'success': True, 'simulation': results.get('simulation', {})})
    except Exception as e:
        return jsonify({'success': False, 'error': detail_public(e)}), 500


def register_network_routes(app):
    """Enregistre le blueprint réseau (compatibilité descendante)."""
    if 'network' not in app.blueprints:
        app.register_blueprint(bp_network)
