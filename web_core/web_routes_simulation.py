#!/usr/bin/env python3
"""
Routes Flask pour la simulation et les variantes (Blueprint).
"""

import os
from pathlib import Path

from flask import Blueprint, current_app, jsonify, render_template, request

from core.erreurs_publiques import detail_public
from core.auth_decorators import require_auth, resolve_actor
from core.database import get_db_session
from core.epanet_patterns import ScenarioInconnu, lire_scenario
from core.models import Organization, Project
from sqlalchemy import select
from web_core.etat_resultats import fichier_local

bp_simulation = Blueprint('simulation', __name__)


@bp_simulation.route('/simulation')
def simulation_select():
    """Page de sélection de projet pour la simulation (filtrée par organisation)."""
    actor, org, role = resolve_actor()
    projects = []

    if org:
        # Récupérer les projets depuis la base multi-tenant
        with get_db_session() as session:
            db_projects = session.execute(
                select(Project).where(Project.org_id == org.id).order_by(Project.created_at.desc())
            ).scalars().all()

            for p in db_projects:
                project_id = p.slug or p.id
                project_path = f'projects/{project_id}'
                has_results = False
                inp_file = None

                # Vérifier le filesystem pour compatibilité
                if os.path.exists(project_path):
                    data_dir = os.path.join(project_path, 'data')
                    inp_files = [f for f in os.listdir(data_dir) if f.endswith('.inp')] if os.path.exists(data_dir) else []
                    has_results = fichier_local(Path(project_path)) is not None
                    inp_file = inp_files[0] if inp_files else None

                projects.append({
                    'name': p.name,
                    'id': project_id,
                    'date': p.created_at.timestamp() if p.created_at else 0,
                    'has_results': has_results,
                    'inp_file': inp_file
                })
    elif not current_app.config.get('AUTH_REQUIRED', True):
        # Fallback pour développement local non partitionné
        projects_dir = 'projects'
        if os.path.exists(projects_dir):
            for name in os.listdir(projects_dir):
                project_path = os.path.join(projects_dir, name)
                if os.path.isdir(project_path):
                    data_dir = os.path.join(project_path, 'data')
                    inp_files = [f for f in os.listdir(data_dir) if f.endswith('.inp')] if os.path.exists(data_dir) else []
                    projects.append({
                        'name': name,
                        'id': name,
                        'date': os.path.getmtime(project_path) if os.path.exists(project_path) else 0,
                        'has_results': fichier_local(Path(project_path)) is not None,
                        'inp_file': inp_files[0] if inp_files else None
                    })

    projects.sort(key=lambda x: x['date'], reverse=True)
    from core.auth_decorators import has_sufficient_role
    from core.demonstrations import lister_demonstrations
    return render_template(
        'simulation_select.html',
        projects=projects,
        demonstrations=lister_demonstrations(),
        peut_copier=bool(org and has_sufficient_role(role or '', 'engineer')),
    )


def _projet_atelier(project_id):
    """Projet ouvert dans l'atelier, filtré par organisation (ADR 0002).

    Renvoie (accessible, infos) ; infos = dict d'affichage (nom, effectifs du réseau) ou None
    pour les projets de démonstration partagés lus sur disque.
    """
    actor, org, role = resolve_actor()
    if org:
        with get_db_session() as session:
            project = session.execute(
                select(Project).where(
                    Project.org_id == org.id,
                    (Project.slug == project_id) | (Project.id == project_id),
                )
            ).scalar_one_or_none()
            if project:
                return True, {
                    'nom': project.name,
                    'noeuds': project.nodes_count,
                    'conduites': project.pipes_count,
                    'reservoirs': project.tanks_count,
                    'pompes': project.pumps_count,
                }
        from core.acces_projet import decision_acces_projet
        if decision_acces_projet(project_id, org) in ('proprietaire', 'demonstration'):
            return True, None
        return False, None
    from flask import current_app
    if not current_app.config.get('AUTH_REQUIRED', True):
        return os.path.exists(f'projects/{project_id}'), None
    return False, None


def _rendre_atelier(project_id, vue):
    accessible, infos = _projet_atelier(project_id)
    if not accessible:
        return "Projet non trouvé", 404

    from core.limites_pression import M_PAR_BAR, PN_BARS
    from core.simulation_profiles import PROFILE_PRESETS

    return render_template(
        'simulation_v2.html',
        project_id=project_id,
        projet_infos=infos,
        vue=vue,
        profiles=PROFILE_PRESETS,
        limites_pn=[(bar, round(bar * M_PAR_BAR, 1)) for bar in PN_BARS],
    )


@bp_simulation.route('/simulation/<project_id>')
def simulation(project_id):
    """Atelier de simulation EPANET (réglages, plan du réseau, lancement)."""
    return _rendre_atelier(project_id, 'atelier')


@bp_simulation.route('/simulation/<project_id>/resultats')
def simulation_resultats(project_id):
    """Résultats de la dernière simulation du projet (page distincte de l'atelier)."""
    return _rendre_atelier(project_id, 'resultats')


@bp_simulation.route('/run_web_simulation', methods=['POST'])
def run_web_simulation():
    """Exécute la simulation web via le système de jobs asynchrones."""
    try:
        data = request.get_json() or {}
        project_id = data.get('project_id')
        scenario = lire_scenario(data.get('scenario', 'normal'))
        config_overrides = data.get('config_overrides', {})

        actor, org, role = resolve_actor()

        if org:
            # Vérifier que le projet appartient à l'organisation
            with get_db_session() as session:
                project = session.execute(
                    select(Project).where(
                        (Project.slug == project_id) | (Project.id == project_id)
                    )
                ).scalar_one_or_none()

                if not project or project.org_id != org.id:
                    return jsonify({'success': False, 'error': 'Projet non trouvé'}), 404

            # Vérifier les droits (engineer minimum pour lancer une simulation)
            from core.auth_decorators import has_sufficient_role
            if not has_sufficient_role(role, "engineer"):
                return jsonify({'success': False, 'error': 'Droits insuffisants'}), 403
        else:
            project_path = f'projects/{project_id}'
            if not os.path.exists(project_path):
                return jsonify({'success': False, 'error': 'Projet non trouvé'}), 404

        # Trouver le fichier INP
        project_path = f'projects/{project_id}'
        inp_path = None
        if os.path.exists(project_path):
            data_dir = os.path.join(project_path, 'data')
            if os.path.exists(data_dir):
                inp_files = [f for f in os.listdir(data_dir) if f.endswith('.inp')]
                if inp_files:
                    inp_path = os.path.join(data_dir, inp_files[0])

        if not inp_path:
            return jsonify({'success': False, 'error': 'Fichier INP non trouvé'}), 404

        # Créer un job asynchrone au lieu d'exécuter synchronously
        from core.jobs import create_job
        from core.tasks import execute_simulation_task

        with get_db_session() as session:
            effective_org_id = str(org.id) if org else None
            if not effective_org_id:
                proj_ref = session.execute(
                    select(Project).where((Project.slug == project_id) | (Project.id == project_id))
                ).scalar_one_or_none()
                if proj_ref:
                    effective_org_id = str(proj_ref.org_id)
                else:
                    # Trouver une organisation par défaut ou la première existante
                    first_org = session.execute(select(Organization)).scalars().first()
                    effective_org_id = str(first_org.id) if first_org else "default-org"

            job = create_job(
                session=session,
                org_id=effective_org_id,
                project_id=project_id,
                job_type="simulation",
                payload={
                    "scenario": scenario,
                    "config_overrides": config_overrides,
                    "inp_path": inp_path,
                },
                status="running",   # exécuté dans cette requête : le worker ne le prend pas
            )

        # Lancer le task asynchrone (en dev, exécute synchronously pour simplifier)
        # En production, utiliser Celery/RQ
        try:
            execute_simulation_task(
                job_id=job.id,
                project_id=project_id,
                inp_path=inp_path,
                scenario=scenario,
                config_overrides=config_overrides,
            )
        except Exception as e:
            import traceback
            traceback.print_exc()
            return jsonify({
                'success': False,
                'error': f'Erreur de simulation: {detail_public(e)}'
            }), 500

        return jsonify({
            'success': True,
            'message': f'Simulation lancée (job_id: {job.id})',
            'job_id': job.id,
            'status': job.status
        })

    except ScenarioInconnu as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': detail_public(e)
        }), 500


@bp_simulation.route('/get_simulation_profiles')
def get_simulation_profiles():
    """Retourne les profils de simulation disponibles (patterns EPANET)."""
    try:
        project_id = request.args.get('project_id')
        from core.donnees_terrain import inp_du_projet, lire
        from core.epanet_patterns import DEFAULT_PATTERNS, PROFIL_MODELE, profil_type
        from core.limites_pression import altitudes_douteuses, avertissement_altitude, pression_requise_du_modele
        from core.modele_inp import duree_du_modele, duree_proposee, profil_du_modele

        projet = Path('projects') / str(project_id or '')
        inp = inp_du_projet(projet) if project_id else None
        mesure = lire(projet, {})['profil'] if inp else None

        # Comme dans EPANET, les profils du modèle s'appliquent par défaut ; un profil mesuré prime sur tout.
        if mesure:
            modele = ('Mesuré (données terrain)', 'Profil horaire relevé sur le réseau, appliqué à toutes les demandes', mesure)
        else:
            modele = ('Celui du modèle', 'Profils de demande enregistrés dans le fichier EPANET du projet',
                      profil_du_modele(inp)['valeurs'] if inp else [1.0] * 24)
        profiles = {PROFIL_MODELE: {'id': PROFIL_MODELE, 'label': modele[0], 'description': modele[1],
                                    'category': 'modele', 'multipliers': modele[2]}}
        for identifiant, profil in ({} if mesure else DEFAULT_PATTERNS).items():
            profiles[identifiant] = {
                'id': identifiant,
                'label': identifiant.capitalize(),
                'description': profil['description'] + ' (remplace les profils du modèle, volume journalier inchangé)',
                'category': profil['category'],
                'multipliers': profil_type(identifiant),
            }

        altitude = avertissement_altitude(altitudes_douteuses(inp)) if inp else None
        return jsonify({
            'success': True,
            'avertissements': [altitude] if altitude else [],
            'profiles': profiles,
            'count': len(profiles),
            'duree_modele_h': duree_du_modele(inp) if inp else None,
            'duree_proposee': duree_proposee(inp) if inp else None,
            'pression_requise': pression_requise_du_modele(inp) if inp else None,
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': detail_public(e)
        }), 500


@bp_simulation.route('/get_simulation_scenarios')
def get_simulation_scenarios():
    """Retourne les scénarios de simulation disponibles."""
    try:
        from core.epanet_patterns import get_available_scenarios

        scenarios = get_available_scenarios()

        scenario_list = {}
        for scenario_id, scenario_data in scenarios.items():
            scenario_list[scenario_id] = {
                'id': scenario_id,
                'label': scenario_data.get('label') or scenario_id.replace('_', ' ').capitalize(),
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
            'error': detail_public(e)
        }), 500


@bp_simulation.route('/get_time_variations')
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
            'error': detail_public(e)
        }), 500


@bp_simulation.route('/apply_variant', methods=['POST'])
def apply_variant():
    """Applique une variante hydraulique."""
    try:
        data = request.get_json()
        project_id = data.get('project_id')
        variant_key = data.get('variant_key')

        from core.results_manager import load_results, write_split_results
        project_path = Path(f'projects/{project_id}')
        results = load_results(project_path, load_export=False)

        # Variante du dernier calcul : « variant_<rang> ». Absente (calcul sans variante, rang hors liste) :
        # 404 explicite et rien n'est écrit, au lieu d'une erreur 500.
        variantes = results.get('variants') if isinstance(results.get('variants'), dict) else {}
        liste = variantes.get('variants') or []
        rang = str(variant_key or '').removeprefix('variant_')
        if not (str(variant_key or '').startswith('variant_') and rang.isdigit() and 1 <= int(rang) <= len(liste)):
            return jsonify({'success': False, 'error': 'Variante introuvable dans le dernier calcul de ce projet.'}), 404

        variantes['selected'] = variant_key
        write_split_results(project_path, results, write_export=False)
        from core.publication_resultats import publier_resultats
        publier_resultats(project_id, project_path)

        return jsonify({
            'success': True,
            'message': f'Variante {variant_key} appliquée avec succès',
            'variant': liste[int(rang) - 1],
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': detail_public(e)
        }), 500


def register_simulation_routes(app):
    """Enregistre le blueprint de simulation (compatibilité descendante)."""
    if 'simulation' not in app.blueprints:
        app.register_blueprint(bp_simulation)
