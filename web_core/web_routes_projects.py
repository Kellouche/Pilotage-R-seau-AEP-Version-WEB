#!/usr/bin/env python3
"""
Routes Flask pour la gestion des projets HydroPilot (Blueprint).
"""

from datetime import datetime
from pathlib import Path
import json
import logging
import os
import shutil
import tempfile

from flask import Blueprint, current_app, jsonify, render_template, request, redirect, url_for
from flask_login import current_user

logger = logging.getLogger(__name__)

from core.erreurs_publiques import detail_public
from core.results_manager import load_results, ResultsNotFoundError
from core.profils_demande import DemandeInvalide, demande_ancienne, lire_demande
from core.project_manager_saas import get_project_manager_saas
from core.results_manager_saas import get_results_manager_saas
from core.acces_projet import PROJETS_DEMONSTRATION, decision_acces_projet
from core.creation_projet import ErreurCreationProjet, creer_projet_depuis_inp
from core.decision_readiness import completer_criteres_anterieurs
from core.demonstrations import (
    _lire_resume_resultats,
    compter_composants_modele,
    lister_demonstrations,
    nom_copie_demonstration,
    obtenir_demonstration,
)
from core.auth_decorators import has_sufficient_role

bp_projects = Blueprint('projects', __name__)


from werkzeug.utils import secure_filename
from sqlalchemy import select, delete
from core.controle_modele import ModeleRefuse, normaliser_modele
from core.inp_parser import parse_inp_file
from core.processus_epanet import ErreurTache, ProcessusInterrompu, ServeurOccupe, executer
from core.auth_decorators import resolve_actor, require_project_access
from core.database import get_db_session
from core.models import Project

def _raison_illisible(chemin: str) -> str:
    """Nos lecteurs ont échoué : EPANET dit à quelle ligne, dans son processus isolé."""
    try:
        executer('controler_modele', {'chemin': os.path.abspath(chemin)})
    except ErreurTache as exc:
        if exc.type_erreur == 'ModeleRefuse':
            return exc.message_erreur
    except (ServeurOccupe, ProcessusInterrompu):
        pass
    return "Ce fichier .inp est illisible. Ouvrez-le dans EPANET, puis utilisez Fichier, Exporter, Réseau."


def _chemin_temporaire_unique(nom_fichier: str) -> tuple[str, str]:
    """Crée un dossier temporaire unique dans UPLOAD_FOLDER et retourne (dossier, chemin_fichier)."""
    upload_folder = current_app.config.get('UPLOAD_FOLDER', 'uploads')
    os.makedirs(upload_folder, exist_ok=True)
    dossier_tmp = tempfile.mkdtemp(dir=upload_folder)
    return dossier_tmp, os.path.join(dossier_tmp, nom_fichier)


@bp_projects.route('/upload', methods=['POST'])
def upload_file():
    """Upload et création d'un projet avec carte réseau initiale."""
    if 'file' not in request.files:
        return jsonify({'error': 'Aucun fichier sélectionné'}), 400

    file = request.files['file']
    if not file or not file.filename:
        return jsonify({'error': 'Aucun fichier sélectionné'}), 400

    orig_filename = file.filename
    clean_filename = secure_filename(orig_filename)
    if not clean_filename.lower().endswith('.inp'):
        return jsonify({'error': 'Format invalide. Seuls les fichiers de modélisation EPANET (.inp) sont acceptés.'}), 400

    actor, org, role = resolve_actor()
    if actor and not org:
        return jsonify({'error': 'Aucune organisation active : import impossible.'}), 403

    raw_project_name = request.form.get('project_name', '').strip() or Path(clean_filename).stem
    dossier_tmp, temp_path = _chemin_temporaire_unique(clean_filename)

    try:
        file.save(temp_path)

        # Validation de syntaxe EPANET (.inp)
        try:
            normaliser_modele(temp_path)
            nodes, links, coords = parse_inp_file(temp_path)
            if not nodes and not links:
                return jsonify({'error': "Ce fichier ne contient aucun nœud ni aucune conduite. Dans EPANET, utilisez Fichier, Exporter, Réseau."}), 400
        except ModeleRefuse as refus:
            return jsonify({'error': str(refus)}), 400
        except Exception as pe:
            logger.info("Modèle illisible à l'import : %s", pe)
            return jsonify({'error': _raison_illisible(temp_path)}), 400

        # Création commune (quotas, identifiant, ArtifactStore, disque, base)
        try:
            project_id, raw_project_name = creer_projet_depuis_inp(
                nom_projet=raw_project_name,
                chemin_inp=temp_path,
                nom_fichier=clean_filename,
                actor=actor,
                org=org,
                nodes_count=len(nodes),
                pipes_count=len(links),
                auth_required=current_app.config.get('AUTH_REQUIRED', True),
            )
        except ErreurCreationProjet as err:
            return jsonify({'error': err.message, **err.extra}), err.code_http

        return jsonify({
            'success': True,
            'project_id': project_id,
            'project_name': raw_project_name,
            'filename': clean_filename,
            'nodes_count': len(nodes),
            'links_count': len(links),
        })
    except FileExistsError as e:
        return jsonify({'error': str(e)}), 409
    except Exception as e:
        return jsonify({'error': f'Erreur lors de la création du projet: {detail_public(e)}'}), 500
    finally:
        shutil.rmtree(dossier_tmp, ignore_errors=True)


@bp_projects.route('/projets/<project_id>/copier', methods=['POST'])
def copier_demonstration(project_id):
    """Copie le fichier modèle d'une démonstration dans l'organisation active."""
    actor, org, role = resolve_actor()
    if not actor:
        return jsonify({'error': 'Non authentifié.'}), 401
    if not org:
        return jsonify({'error': 'Aucune organisation active : copie impossible.'}), 403
    if not has_sufficient_role(role or '', 'engineer'):
        return jsonify({'error': 'Droits insuffisants pour copier un réseau de démonstration.'}), 403
    if decision_acces_projet(project_id, org) != 'demonstration':
        return jsonify({'error': 'Ressource introuvable.'}), 404

    demo = obtenir_demonstration(project_id)
    if not demo:
        return jsonify({'error': 'Ressource introuvable.'}), 404

    try:
        nb_noeuds, nb_conduites = compter_composants_modele(demo['chemin_modele'])
    except Exception as exc:
        return jsonify({'error': f'Le fichier modèle est illisible : {exc}'}), 500

    nouveau_nom = nom_copie_demonstration(demo['nom'], org.id)
    dossier_tmp, temp_path = _chemin_temporaire_unique(demo['fichier'])
    try:
        shutil.copy2(demo['chemin_modele'], temp_path)
        nouvel_id, nom_final = creer_projet_depuis_inp(
            nom_projet=nouveau_nom,
            chemin_inp=temp_path,
            nom_fichier=demo['fichier'],
            actor=actor,
            org=org,
            nodes_count=nb_noeuds,
            pipes_count=nb_conduites,
            auth_required=current_app.config.get('AUTH_REQUIRED', True),
        )
        return jsonify({'success': True, 'project_id': nouvel_id, 'project_name': nom_final}), 201
    except ErreurCreationProjet as err:
        return jsonify({'error': err.message, **err.extra}), err.code_http
    finally:
        shutil.rmtree(dossier_tmp, ignore_errors=True)


def _fetch_projects_for_actor():
    """Récupère les projets filtrés pour l'organisation de l'acteur courant."""
    actor, org, role = resolve_actor()
    projects, projects_dir = [], 'projects'

    if org:
        ids_en_base = set()
        with get_db_session() as session:
            db_projects = session.execute(
                select(Project).where(Project.org_id == org.id).order_by(Project.created_at.desc())
            ).scalars().all()
            results_manager = get_results_manager_saas()
            for p in db_projects:
                project_id = p.slug or p.id
                ids_en_base.add(project_id)
                status = getattr(p, 'status', 'NEW') or 'NEW'
                date = p.created_at.strftime('%Y-%m-%d %H:%M:%S') if p.created_at else ''
                try:
                    results = results_manager.load_results_summary(org_id=str(org.id), project_id=project_id)
                    status = results.get('summary', {}).get('overall_status', status)
                    date = results.get('project_info', {}).get('timestamp', date)
                except ResultsNotFoundError:
                    project_path = Path(projects_dir) / project_id
                    if project_path.exists():
                        status, date = _lire_resume_resultats(project_path)
                except Exception as exc:
                    logger.warning("Résultats illisibles pour %s : %s", project_id, exc)
                    status = 'non simulé'
                projects.append({
                    'id': project_id, 'name': p.name, 'date': date, 'status': status,
                    'nodes_count': p.nodes_count, 'pipes_count': p.pipes_count, 'local': False,
                })

        slug_local = str(current_app.config.get('ORG_PROJETS_LOCAUX', '') or '').strip()
        if slug_local and str(getattr(org, 'slug', '') or '') == slug_local and os.path.isdir(projects_dir):
            for nom in os.listdir(projects_dir):
                if nom in PROJETS_DEMONSTRATION or nom in ids_en_base:
                    continue
                project_path, data_dir = Path(projects_dir) / nom, Path(projects_dir) / nom / 'data'
                if not project_path.is_dir() or not data_dir.is_dir():
                    continue
                inp_files = [f for f in os.listdir(data_dir) if f.endswith('.inp')]
                if not inp_files or decision_acces_projet(nom, org) != 'proprietaire':
                    continue
                status, date = _lire_resume_resultats(project_path)
                try:
                    nb_noeuds, nb_conduites = compter_composants_modele(data_dir / inp_files[0])
                except Exception:
                    nb_noeuds, nb_conduites = None, None
                projects.append({
                    'id': nom, 'name': inp_files[0].replace('.inp', '').replace('_', ' '),
                    'date': date, 'status': status, 'nodes_count': nb_noeuds, 'pipes_count': nb_conduites, 'local': True,
                })
    elif not current_app.config.get('AUTH_REQUIRED', True) and os.path.exists(projects_dir):
        for project_id in os.listdir(projects_dir):
            if project_id in PROJETS_DEMONSTRATION:
                continue
            project_path, data_dir = Path(projects_dir) / project_id, Path(projects_dir) / project_id / 'data'
            if project_path.is_dir() and data_dir.is_dir():
                inp_files = [f for f in os.listdir(data_dir) if f.endswith('.inp')]
                if inp_files:
                    status, date = _lire_resume_resultats(project_path)
                    projects.append({
                        'id': project_id, 'name': inp_files[0].replace('.inp', '').replace('_', ' '),
                        'date': date, 'status': status, 'local': True,
                    })

    projects.sort(key=lambda x: str(x.get('date', '')), reverse=True)
    return projects, org, role


def _supprimer_dossier_local(project_path: str) -> None:
    from core.donnees_personnelles import supprimer_dossier_local
    supprimer_dossier_local(project_path)


@bp_projects.route('/delete_project/<project_id>', methods=['DELETE'])
@require_project_access(min_role="engineer")
def delete_project(project_id):
    """Supprime un projet et tous ses fichiers."""
    try:
        actor, org, role = resolve_actor()

        # Libérer les handles de fichiers EPANET / epyt ouverts
        import gc
        gc.collect()

        project_path = f'projects/{project_id}'
        if org:
            # Artefacts stockés, puis copie de travail locale : les deux, sinon le modèle du client resterait.
            get_project_manager_saas().delete_project(org_id=str(org.id), project_id=project_id)
        elif not os.path.exists(project_path):
            return jsonify({'success': False, 'error': 'Projet non trouvé'}), 404
        if os.path.exists(project_path):
            _supprimer_dossier_local(project_path)

        # Suppression cohérente en base de données
        with get_db_session() as session:
            session.execute(
                delete(Project).where((Project.id == project_id) | (Project.slug == project_id))
            )
            session.commit()

        return jsonify({
            'success': True,
            'message': f'Projet {project_id} supprimé avec succès'
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Erreur lors de la suppression: {detail_public(e)}'
        }), 500


@bp_projects.route('/projects')
def list_projects():
    """Liste tous les projets analysés pour l'organisation active."""
    if current_user.is_authenticated and getattr(current_user, "is_superadmin", False):
        return redirect(url_for("admin.list_subscribers"))

    projects, org, role = _fetch_projects_for_actor()
    demonstrations = lister_demonstrations()
    peut_copier = bool(org and has_sufficient_role(role or '', 'engineer'))
    return render_template(
        'projects.html',
        projects=projects,
        demonstrations=demonstrations,
        peut_copier=peut_copier,
        current_org=org,
        current_role=role,
    )


@bp_projects.route('/projects_list')
def projects_list():
    """Retourne la liste des projets et des démonstrations (JSON) pour l'organisation active."""
    projects, _, _ = _fetch_projects_for_actor()
    return jsonify({'projects': projects, 'demonstrations': lister_demonstrations()})


@bp_projects.route('/load_project/<project_id>')
@require_project_access(min_role="viewer")
def load_project(project_id):
    """Charge un projet existant."""
    actor, org, role = resolve_actor()

    try:
        # Essayer ArtifactStore si organisation présente
        if org:
            results_manager = get_results_manager_saas()
            try:
                results = results_manager.load_results(
                    org_id=str(org.id),
                    project_id=project_id,
                    load_export=True,
                )
                return jsonify({'success': True, 'results': results})
            except ResultsNotFoundError:
                # Fallback vers filesystem local
                pass

        # Fallback rétro-compatible filesystem
        project_path = f'projects/{project_id}'
        if not os.path.exists(project_path):
            return jsonify({'error': 'Projet non trouvé'}), 404

        results = load_results(Path(project_path), load_export=True)
        return jsonify({'success': True, 'results': results})
    except Exception as e:
        return jsonify({'error': f'Erreur lors du chargement: {detail_public(e)}'}), 500


def _workflow_auto_du_projet(project_path: Path):
    """Métadonnées de comparaison survivantes : fichier stable, sinon dernier rapport de screening."""
    try:
        stable = project_path / 'outputs' / 'workflow_auto.json'
        if stable.exists():
            return json.loads(stable.read_text(encoding='utf-8'))
        rapports = project_path / 'reports' / 'rapports'
        if rapports.is_dir():
            fichiers = sorted(rapports.glob('workflow_auto_screening_*.json'), key=lambda p: p.stat().st_mtime, reverse=True)
            if fichiers:
                payload = json.loads(fichiers[0].read_text(encoding='utf-8'))
                return payload.get('workflow_auto') or None
    except (OSError, ValueError):
        return None
    return None


def _est_comparaison(results: dict) -> bool:
    return (results.get('workflow_auto') or {}).get('phase') == 'screening_completed'


def _alleger(results: dict) -> dict:
    """Retire de la réponse le détail nœud par nœud des heures critiques, qu'aucune page ne lit, et les copies des chemins critiques.

    Les pages lisent les chemins dans « desktop_result ». Tout reste dans le fichier de résultats du projet ; seul ce qui est envoyé au navigateur est allégé.
    """
    croisement = (results.get('desktop_result') or {}).get('crossing_analysis')
    if isinstance(croisement, dict):
        croisement.pop('critical_hours', None)
        if isinstance(croisement.get('temporal_spatial_crossing'), dict):
            croisement['temporal_spatial_crossing'].pop('critical_hours_data', None)
    chemins = (results.get('desktop_result') or {}).get('critical_paths_analysis')
    for bloc in ('simulation', 'decision_intelligence'):
        copie = results.get(bloc)
        if chemins and isinstance(copie, dict) and copie.get('critical_paths_analysis') == chemins:
            del copie['critical_paths_analysis']
    return results


def _signaler_comparaison(results: dict, project_id: str) -> dict:
    """Résultat d'un calcul seul : une comparaison plus ancienne est signalée, jamais mêlée à lui."""
    projet = Path('projects') / project_id
    if _est_comparaison(results):
        return results
    stable = projet / 'outputs' / 'workflow_auto.json'
    pire = str((_workflow_auto_du_projet(projet) or {}).get('worst_scenario') or '') if stable.exists() else ''
    if pire and (projet / 'outputs' / 'scenarios' / pire).is_dir():
        results['comparaison_enregistree'] = {
            'scenario': pire,
            'date': datetime.fromtimestamp(stable.stat().st_mtime).isoformat(timespec='seconds'),
        }
    return results


@bp_projects.route('/get_project_results/<project_id>')
@require_project_access(min_role="viewer")
def get_project_results(project_id):
    """Retourne les résultats complets d'un projet, ou d'un scénario donné (?scenario=POINTE)."""
    scenario = str(request.args.get('scenario') or '').strip().upper()
    if scenario:
        if len(scenario) > 30 or not all(c.isalnum() or c in '_-' for c in scenario):
            return jsonify({'error': 'Scénario invalide'}), 400
        dossier = Path('projects') / project_id / 'outputs' / 'scenarios' / scenario
        if not dossier.exists():
            return jsonify({'error': 'Scénario non trouvé'}), 404
        try:
            results = load_results(dossier, load_export=True)
        except ResultsNotFoundError:
            return jsonify({'error': 'Résultats du scénario non trouvés'}), 404
        # La comparaison et ses métadonnées décrivent l'ensemble des scénarios, pas la série choisie.
        try:
            racine = load_results(Path('projects') / project_id, load_export=False)
            if _est_comparaison(racine):
                workflow = racine['workflow_auto']
            else:
                workflow = _workflow_auto_du_projet(Path('projects') / project_id)
                infos = racine.get('project_info') or {}
                results['dernier_calcul'] = {'scenario': infos.get('scenario'), 'date': infos.get('timestamp')}
            if workflow:
                results['workflow_auto'] = workflow
            if racine.get('params_used') and not results.get('params_used'):
                results['params_used'] = racine['params_used']
        except ResultsNotFoundError:
            pass
        return jsonify(_alleger(completer_criteres_anterieurs(results)))
    try:
        actor, org, role = resolve_actor()

        # Essayer ArtifactStore si organisation présente
        if org:
            results_manager = get_results_manager_saas()
            try:
                results = results_manager.load_results(
                    org_id=str(org.id),
                    project_id=project_id,
                    load_export=True,
                )
                return jsonify(_signaler_comparaison(_alleger(completer_criteres_anterieurs(results)), project_id))
            except ResultsNotFoundError:
                # Fallback vers filesystem local
                pass

        # Fallback rétro-compatible filesystem
        project_path = Path(f'projects/{project_id}')
        try:
            results = load_results(project_path, load_export=True)
        except ResultsNotFoundError:
            return jsonify({'error': 'Résultats non trouvés'}), 404

        return jsonify(_signaler_comparaison(_alleger(completer_criteres_anterieurs(results)), project_id))

    except Exception as e:
        return jsonify({'error': detail_public(e)}), 500


# Réglages enregistrables : ceux de l'atelier (static/js/hp-reglages.js), puis les noms acceptés auparavant par l'API.
CLES_REGLAGES = (
    'demande', 'demand_profile', 'scenario', 'duration', 'pressure_min', 'pressure_max', 'pn_bar', 'velocity_min', 'velocity_max',
    'start_setpoint', 'max_iterations', 'time_step', 'initial_state', 'pump_mode', 'threshold_pressure', 'threshold_energy',
    'threshold_velocity', 'threshold_non_conformity', 'comparative_scope', 'ignore_curves', 'sources_seules',
    'ignore_hydraulic_audit', 'compact_console', 'skip_pdf_reports', 'skip_pressure_profiles',
    'generer_graphiques_haute_resolution', 'modification_debit',
    'pressureMin', 'pressureMax', 'pressionNominale', 'velocityMin', 'velocityMax', 'consigneStart', 'maxRounds', 'timeStep',
    'etatStart', 'pumpMode', 'seuilRecurrencePression', 'seuilRecurrenceEnergie', 'seuilRecurrenceVitesse',
    'seuilListingNonConformites', 'comparatifScope', 'skipCourbes', 'skipAuditHydraulique', 'consoleCompact', 'selectedProfile',
    'selectedScenario', 'timeVariation', 'genererGraphiquesHauteResolution', 'skipPdfReports', 'skipPressureProfiles',
)


@bp_projects.route('/save_scenario/<project_id>', methods=['POST'])
@require_project_access(min_role="engineer")
def save_scenario(project_id):
    """Sauvegarde un scénario de simulation."""
    try:
        actor, org, role = resolve_actor()
        data = request.get_json()

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        scenario_name = (
            str(data.get('scenario_name') or data.get('name') or f'scenario_{timestamp}')
            .strip()
            .replace('/', '_')
            .replace('\\', '_')
        )

        config = {k: data[k] for k in CLES_REGLAGES if k in data}
        if 'demande' in config:
            config['demande'] = lire_demande(config['demande'])

        payload = {
            'name': str(data.get('name') or scenario_name),
            'description': str(data.get('description') or '').strip(),
            'created_at': datetime.now().isoformat(),
            'type': 'custom_user_scenario',
            'config': config,
        }

        # Stocker dans ArtifactStore si organisation présente
        if org:
            project_manager = get_project_manager_saas()
            scenario_key = f"scenarios/{scenario_name}.json"
            try:
                project_manager.put_project_artifact(
                    org_id=str(org.id),
                    project_id=project_id,
                    artifact_path=scenario_key,
                    data=json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8"),
                    content_type="application/json",
                )
            except Exception as e:
                logger.warning(f"Stockage ArtifactStore échoué (fallback filesystem): {e}")
                # Fallback vers filesystem
                scenarios_dir = f'projects/{project_id}/scenarios'
                os.makedirs(scenarios_dir, exist_ok=True)
                scenario_path = f'{scenarios_dir}/{scenario_name}.json'
                with open(scenario_path, 'w', encoding='utf-8') as f:
                    json.dump(payload, f, indent=2, ensure_ascii=False)
        else:
            # Fallback rétro-compatible filesystem
            scenarios_dir = f'projects/{project_id}/scenarios'
            os.makedirs(scenarios_dir, exist_ok=True)
            scenario_path = f'{scenarios_dir}/{scenario_name}.json'
            with open(scenario_path, 'w', encoding='utf-8') as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)

        return jsonify({
            'success': True,
            'scenario_name': scenario_name,
            'message': f'Scénario "{scenario_name}" sauvegardé avec succès'
        })

    except DemandeInvalide as refus:
        return jsonify({'success': False, 'error': str(refus)}), 400
    except Exception as e:
        return jsonify({
            'success': False,
            'error': detail_public(e)
        })


@bp_projects.route('/list_scenarios/<project_id>', methods=['GET'])
def list_scenarios(project_id):
    """Liste tous les scénarios disponibles pour un projet."""
    try:
        actor, org, role = resolve_actor()
        scenarios = []

        # Essayer ArtifactStore si organisation présente
        if org:
            project_manager = get_project_manager_saas()
            try:
                scenario_keys = project_manager.list_project_artifacts(
                    org_id=str(org.id),
                    project_id=project_id,
                    prefix="scenarios/",
                )
                for key in scenario_keys:
                    if key.endswith('.json'):
                        try:
                            data_bytes = project_manager.get_project_artifact(
                                org_id=str(org.id),
                                project_id=project_id,
                                artifact_path=key,
                            )
                            scenario_data = json.loads(data_bytes.decode("utf-8"))
                            if isinstance(scenario_data, dict) and 'config' in scenario_data:
                                scenario_name = str(scenario_data.get('name') or key[:-5])
                                scenario_config = dict(scenario_data.get('config', {}) or {})
                                scenario_desc = str(scenario_data.get('description', '') or '')
                            else:
                                scenario_name = key[:-5]
                                scenario_config = dict(scenario_data or {})
                                scenario_desc = str(scenario_data.get('description', '') if isinstance(scenario_data, dict) else '')
                            scenarios.append({
                                'name': scenario_name,
                                'description': scenario_desc,
                                'config': scenario_config,
                                'created_at': scenario_data.get('created_at', datetime.now().isoformat())
                            })
                        except Exception as e:
                            logger.warning(f"Erreur lecture scénario {key}: {e}")
            except Exception as e:
                logger.warning(f"Listing ArtifactStore échoué (fallback filesystem): {e}")

        # Fallback vers filesystem local
        if not scenarios:
            scenarios_dir = f'projects/{project_id}/scenarios'
            if os.path.exists(scenarios_dir):
                for file_path in os.listdir(scenarios_dir):
                    if file_path.endswith('.json'):
                        scenario_path = f'{scenarios_dir}/{file_path}'
                        with open(scenario_path, 'r', encoding='utf-8') as f:
                            scenario_data = json.load(f)
                            if isinstance(scenario_data, dict) and 'config' in scenario_data:
                                scenario_name = str(scenario_data.get('name') or file_path[:-5])
                                scenario_config = dict(scenario_data.get('config', {}) or {})
                                scenario_desc = str(scenario_data.get('description', '') or '')
                            else:
                                scenario_name = file_path[:-5]
                                scenario_config = dict(scenario_data or {})
                                scenario_desc = str(scenario_data.get('description', '') if isinstance(scenario_data, dict) else '')
                            scenarios.append({
                                'name': scenario_name,
                                'description': scenario_desc,
                                'config': scenario_config,
                                'created_at': os.path.getmtime(scenario_path)
                            })

        for regle in scenarios:   # réglages d'avant l'ADR 0031 : le scénario et le profil type deviennent la même demande
            config = regle['config']
            if 'demande' not in config and ('scenario' in config or 'demand_profile' in config):
                config['demande'] = demande_ancienne(config)
        scenarios.sort(key=lambda x: str(x.get('created_at', '')), reverse=True)

        return jsonify(scenarios)

    except Exception as e:
        return jsonify({
            'success': False,
            'error': detail_public(e)
        })


def register_project_routes(app):
    """Enregistre le blueprint des projets (compatibilité descendante)."""
    if 'projects' not in app.blueprints:
        app.register_blueprint(bp_projects)
