#!/usr/bin/env python3
"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-24
Objet : Routes Flask pour la gestion des outputs (cartes, courbes, rapports) (Blueprint).
"""

import io
import logging
import os
import zipfile
from pathlib import Path

from flask import Blueprint, jsonify, render_template, send_file, send_from_directory

from markupsafe import escape

from core.erreurs_publiques import detail_public
from core.auth_decorators import resolve_actor
from core.project_manager_saas import get_project_manager_saas

import mimetypes
from sqlalchemy import select
from core.database import get_db_session
from core.models import Project
from web_core.etat_resultats import sans_resultats
from web_core.web_routes_export import executer_figures

logger = logging.getLogger(__name__)

bp_outputs = Blueprint('outputs', __name__)


def _resolve_project_org_id(project_id: str) -> str:
    """Résout l'org_id du projet soit depuis la session soit depuis la base relationnelle."""
    actor, org, role = resolve_actor()
    if org and getattr(org, 'id', None):
        return str(org.id)
    try:
        with get_db_session() as session:
            proj = session.execute(
                select(Project).where((Project.slug == project_id) | (Project.id == project_id))
            ).scalar_one_or_none()
            if proj and proj.org_id:
                return str(proj.org_id)
    except Exception:
        pass
    return ""


@bp_outputs.route('/static/curves/<project_id>/<filename>')
def serve_curve(project_id, filename):
    """Servir les fichiers de courbes générés (ArtifactStore avec fallback filesystem)."""
    try:
        org_id = _resolve_project_org_id(project_id)
        if org_id:
            project_manager = get_project_manager_saas()
            artifact_rel = f"outputs/courbes/pression_vitesse/{filename}"
            data_bytes = project_manager.get_project_artifact(org_id, project_id, artifact_rel)
            if data_bytes:
                content_type, _ = mimetypes.guess_type(filename)
                return send_file(
                    io.BytesIO(data_bytes),
                    mimetype=content_type or 'image/png',
                    download_name=Path(filename).name,
                )

        curves_dir = os.path.abspath(f'projects/{project_id}/outputs/courbes/pression_vitesse')
        return send_from_directory(curves_dir, filename)
    except Exception as e:
        logger.info("Fichier non servi : %s", e)
        return "Fichier introuvable", 404


@bp_outputs.route('/download_curves/<project_id>')
def download_curves(project_id):
    """Télécharger tous les fichiers de courbes générés."""
    try:
        org_id = _resolve_project_org_id(project_id)
        project_manager = get_project_manager_saas()
        zip_buffer = io.BytesIO()

        if org_id:
            try:
                keys = project_manager.list_project_artifacts(
                    org_id=org_id,
                    project_id=project_id,
                    prefix="outputs/courbes/",
                )
                if keys:
                    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                        for key in keys:
                            data = project_manager.get_project_artifact(org_id, project_id, key)
                            if data:
                                fname = Path(key).name
                                zip_file.writestr(fname, data)
                    zip_buffer.seek(0)
                    return send_file(
                        zip_buffer,
                        mimetype='application/zip',
                        as_attachment=True,
                        download_name=f'courbes_{project_id}.zip'
                    )
            except Exception as e:
                logger.warning("Téléchargement zip courbes via store échoué : %s", e)

        # Fallback filesystem
        project_path = f'projects/{project_id}'
        curves_dir = f'{project_path}/outputs/courbes/pression_vitesse'

        if not os.path.exists(curves_dir):
            return "Aucune courbe disponible", 404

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
        return "Export impossible : " + escape(detail_public(e)), 500


@bp_outputs.route('/download_maps/<project_id>')
def download_maps(project_id):
    """Télécharger tous les fichiers de cartes générés."""
    try:
        org_id = _resolve_project_org_id(project_id)
        project_manager = get_project_manager_saas()
        zip_buffer = io.BytesIO()

        if org_id:
            try:
                keys = project_manager.list_project_artifacts(
                    org_id=org_id,
                    project_id=project_id,
                    prefix="outputs/cartes/",
                )
                if keys:
                    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                        for key in keys:
                            data = project_manager.get_project_artifact(org_id, project_id, key)
                            if data:
                                fname = Path(key).name
                                zip_file.writestr(fname, data)
                    zip_buffer.seek(0)
                    return send_file(
                        zip_buffer,
                        mimetype='application/zip',
                        as_attachment=True,
                        download_name=f'cartes_{project_id}.zip'
                    )
            except Exception as e:
                logger.warning("Téléchargement zip cartes via store échoué : %s", e)

        # Fallback filesystem
        project_path = f'projects/{project_id}'
        maps_dir = f'{project_path}/outputs/cartes'

        if not os.path.exists(maps_dir):
            return "Aucune carte disponible", 404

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
        return "Export impossible : " + escape(detail_public(e)), 500


@bp_outputs.route('/projects/<project_id>/outputs/<path:filename>')
def serve_project_outputs(project_id, filename):
    """Servir les fichiers de outputs d'un projet (cartes, courbes, etc.)."""
    try:
        org_id = _resolve_project_org_id(project_id)
        if org_id:
            project_manager = get_project_manager_saas()
            data_bytes = project_manager.get_project_artifact(org_id, project_id, f"outputs/{filename}")
            if data_bytes:
                content_type, _ = mimetypes.guess_type(filename)
                return send_file(
                    io.BytesIO(data_bytes),
                    mimetype=content_type or 'application/octet-stream',
                    download_name=Path(filename).name,
                )

        outputs_dir = os.path.abspath(f'projects/{project_id}/outputs')
        return send_from_directory(outputs_dir, filename)
    except Exception as e:
        logger.info("Fichier non servi : %s", e)
        return "Fichier introuvable", 404


@bp_outputs.route('/outputs/<project_id>/<path:filename>')
def serve_outputs(project_id, filename):
    """Sert les fichiers outputs (cartes, courbes, rapports)."""
    try:
        org_id = _resolve_project_org_id(project_id)
        if org_id:
            project_manager = get_project_manager_saas()
            data_bytes = project_manager.get_project_artifact(org_id, project_id, f"outputs/{filename}")
            if data_bytes:
                content_type, _ = mimetypes.guess_type(filename)
                return send_file(
                    io.BytesIO(data_bytes),
                    mimetype=content_type or 'application/octet-stream',
                    download_name=Path(filename).name,
                )

        outputs_path = os.path.abspath(f'projects/{project_id}/outputs')
        if not os.path.exists(outputs_path):
            return "Dossier outputs non trouvé", 404

        return send_from_directory(outputs_path, filename)
    except Exception as e:
        logger.info("Fichier non servi : %s", e)
        return "Fichier introuvable", 404


@bp_outputs.route('/get_outputs_list/<project_id>')
def get_outputs_list(project_id):
    """Retourne la liste des fichiers outputs disponibles."""
    try:
        actor, org, role = resolve_actor()
        result = {'cartes': [], 'courbes': [], 'rapports': [], 'logs': []}

        # Essayer ArtifactStore si organisation présente
        if org:
            project_manager = get_project_manager_saas()
            try:
                artifact_keys = project_manager.list_project_artifacts(
                    org_id=str(org.id),
                    project_id=project_id,
                    prefix="outputs/",
                )
                for key in artifact_keys:
                    # Les clés portent le préfixe « outputs/ » ; même classement que la lecture du disque.
                    chemin = key.removeprefix('outputs/')
                    dossier, filename = chemin.split('/')[0], chemin.split('/')[-1]
                    document = dossier in ('rapports', 'logs')
                    if not document and not filename.lower().endswith('.png'):
                        continue
                    categorie = dossier if dossier in result else 'courbes'
                    result[categorie].append({
                        'name': Path(filename).stem.replace('_', ' ').title(),
                        'path': chemin,
                        'category': categorie,
                        'type': 'document' if document else 'image',
                        'url': f'/outputs/{project_id}/{chemin}',
                        'size': 0,  # Taille non disponible depuis ArtifactStore sans get
                    })
            except Exception as e:
                logger.warning(f"Listing ArtifactStore échoué (fallback filesystem): {e}")

        # Fallback vers filesystem local
        if not any(result.values()):
            outputs_path = Path(f'projects/{project_id}/outputs')
            if outputs_path.exists():
                # Get all PNG files recursively from outputs directory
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
                    file_entry = {
                        'name': img_file.stem.replace('_', ' ').title(),
                        'path': str(rel_path).replace('\\', '/'),
                        'category': category,
                        'type': 'image' if is_image else 'document',
                        'url': f'/outputs/{project_id}/{str(rel_path).replace(chr(92), "/")}',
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
                                result[category].append({
                                    'name': file.stem.replace('_', ' ').title(),
                                    'path': str(rel_path).replace('\\', '/'),
                                    'category': category,
                                    'type': 'document',
                                    'url': f'/outputs/{project_id}/{str(rel_path).replace(chr(92), "/")}',
                                    'size': file.stat().st_size
                                })

        return jsonify(result)

    except Exception as e:
        return jsonify({'cartes': [], 'courbes': [], 'rapports': [], 'logs': [], 'error': detail_public(e)})


@bp_outputs.route('/generate_pressure_loss_profiles/<project_id>')
def generate_pressure_loss_profiles(project_id):
    """Trace les profils de perte de charge du dernier calcul, dans un processus à part."""
    if not (Path('projects') / project_id).exists():
        return jsonify({'error': 'Projet non trouvé'}), 404
    lot, refus = executer_figures('profils_perte_de_charge', {'project_id': project_id})
    if refus:
        return refus
    fichiers = [{
        'name': f['nom'].replace('_', ' ').title(),
        'path': f['chemin'],
        'url': f"/outputs/{project_id}/{f['chemin']}",
        'size': f['taille'],
    } for f in lot['fichiers']]
    return jsonify({'success': True, 'count': len(fichiers), 'files': fichiers})


@bp_outputs.route('/get_pressure_loss_data/<project_id>')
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
        return jsonify({'error': detail_public(e)}), 500


@bp_outputs.route('/outputs/<project_id>')
@bp_outputs.route('/outputs_viewer/<project_id>')
def outputs_viewer(project_id):
    """Visualiseur des outputs (cartes, courbes, rapports)."""
    project_path = f'projects/{project_id}'
    if not os.path.exists(project_path):
        return "Projet non trouvé", 404

    return render_template('outputs_viewer.html', project_id=project_id, sans_resultats=sans_resultats(project_id))


# -----------------------------------------------------------------------
# Routes data_csv/ — données brutes reproductibles sous Excel
# -----------------------------------------------------------------------

@bp_outputs.route('/get_data_csv_list/<project_id>')
def get_data_csv_list(project_id):
    """
    Retourne la liste des fichiers CSV bruts disponibles dans data_csv/.
    """
    try:
        data_csv_dir = Path(f'projects/{project_id}/data_csv')
        if not data_csv_dir.exists():
            return jsonify({'success': True, 'files': [], 'count': 0})

        files_info = []
        for csv_file in sorted(data_csv_dir.glob('*.csv')):
            curve_type = ''
            stem_lower = csv_file.stem.lower()
            if 'pression' in stem_lower or 'pressure' in stem_lower:
                curve_type = 'pression'
            elif 'vitesse' in stem_lower or 'velocity' in stem_lower:
                curve_type = 'vitesse'
            elif 'pdc' in stem_lower or 'chute' in stem_lower or 'perte' in stem_lower:
                curve_type = 'perte_de_charge'
            elif 'stats' in stem_lower or 'statistiques' in stem_lower:
                curve_type = 'statistiques'
            elif 'croisement' in stem_lower or 'crossing' in stem_lower:
                curve_type = 'croisement'
            else:
                curve_type = 'autre'

            files_info.append({
                'name': csv_file.name,
                'url': f'/data_csv/{project_id}/{csv_file.name}',
                'size_kb': round(csv_file.stat().st_size / 1024, 1),
                'curve_type': curve_type,
            })

        return jsonify({'success': True, 'files': files_info, 'count': len(files_info)})

    except Exception as e:
        return jsonify({'success': False, 'error': detail_public(e)}), 500


@bp_outputs.route('/data_csv/<project_id>/<filename>')
def serve_data_csv_file(project_id, filename):
    """
    Sert un fichier CSV individuel depuis data_csv/ d'un projet.
    Force le Content-Disposition attachment pour déclencher le téléchargement.
    """
    try:
        data_csv_dir = Path(f'projects/{project_id}/data_csv').resolve()
        file_path = (data_csv_dir / filename).resolve()
        if not file_path.exists() or not file_path.is_file():
            return 'Fichier CSV non trouvé', 404
        if data_csv_dir not in file_path.parents and file_path.parent != data_csv_dir:
            return 'Accès refusé', 403
        return send_file(
            str(file_path),
            mimetype='text/csv; charset=utf-8',
            as_attachment=True,
            download_name=filename,
        )
    except Exception as e:
        return "Export impossible : " + escape(detail_public(e)), 500


@bp_outputs.route('/download_data_csv/<project_id>')
def download_data_csv(project_id):
    """
    Télécharge tous les fichiers data_csv/ d'un projet dans une archive ZIP.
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
        return "Export impossible : " + escape(detail_public(e)), 500


def register_outputs_routes(app):
    """Enregistre le blueprint des outputs (compatibilité descendante)."""
    if 'outputs' not in app.blueprints:
        app.register_blueprint(bp_outputs)
