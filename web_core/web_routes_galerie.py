"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Routes de la galerie des sorties graphiques (Blueprint) :
        - GET /galerie/<projet>/figures            : figures classées (thèmes, titres, doublons,
                                                     figures écartées) et documents du calcul ;
        - GET /galerie/<projet>/vignette/<chemin>  : vignette WebP d'une figure.
        Cloisonnement multi-tenant : require_project_access (projet d'une autre organisation → 404).
        Lecture dans l'ArtifactStore de l'organisation, repli sur le dossier local du projet.
"""

from __future__ import annotations

import logging
from pathlib import Path

from flask import Blueprint, Response, abort, g, jsonify

from core.auth_decorators import require_project_access
from core.galerie_sorties import chemin_sur, classer, empreinte_et_dimensions, empreinte_memorisee, est_image, vignette
from core.project_manager_saas import get_project_manager_saas

logger = logging.getLogger(__name__)

bp_galerie = Blueprint('galerie', __name__)

DOSSIERS_DOCUMENTS = ('rapports', 'logs')


def _org_id() -> str | None:
    org = getattr(g, 'current_org', None)
    return str(org.id) if org is not None and getattr(org, 'id', None) else None


def _fichiers_artifactstore(project_id: str) -> list[dict]:
    org_id = _org_id()
    if not org_id:
        return []
    gestionnaire = get_project_manager_saas()
    try:
        cles = gestionnaire.list_project_artifacts(org_id=org_id, project_id=project_id, prefix='outputs/')
    except Exception as erreur:   # stockage indisponible : repli sur le dossier local
        logger.warning("Listage ArtifactStore échoué (%s) : %s", project_id, erreur)
        return []
    fichiers = []
    for cle in cles:
        chemin = cle[len('outputs/'):] if cle.startswith('outputs/') else cle
        if chemin_sur(chemin):
            fichiers.append({
                'chemin': chemin, 'taille': 0, 'cle': None, 'date': None,
                'lire': (lambda c=chemin: gestionnaire.get_project_artifact(org_id, project_id, f'outputs/{c}') or b''),
            })
    return fichiers


def _fichiers_locaux(project_id: str) -> list[dict]:
    racine = Path('projects') / project_id / 'outputs'
    if not racine.is_dir():
        return []
    fichiers = []
    for fichier in racine.rglob('*'):
        if not fichier.is_file():
            continue
        etat = fichier.stat()
        chemin = fichier.relative_to(racine).as_posix()
        fichiers.append({
            'chemin': chemin, 'taille': etat.st_size, 'date': etat.st_mtime,
            'cle': (project_id, chemin, etat.st_size, etat.st_mtime_ns),
            'lire': fichier.read_bytes,
        })
    return fichiers


def _fichiers(project_id: str) -> list[dict]:
    return _fichiers_artifactstore(project_id) or _fichiers_locaux(project_id)


@bp_galerie.route('/galerie/<project_id>/figures')
@require_project_access(min_role='viewer')
def figures(project_id):
    """Figures du calcul classées pour la galerie, et documents texte du dossier des sorties."""
    fichiers = _fichiers(project_id)
    if not fichiers and not (Path('projects') / project_id).is_dir():
        return jsonify({'error': f"Projet « {project_id} » introuvable."}), 404

    images, documents = [], []
    for f in fichiers:
        if est_image(f['chemin']):
            try:
                if f['cle']:
                    empreinte, dimensions = empreinte_memorisee(f['cle'], f['lire'])
                    taille = f['taille']
                else:
                    octets = f['lire']()
                    empreinte, dimensions = empreinte_et_dimensions(octets)
                    taille = len(octets)
            except Exception as erreur:   # image illisible : ignorée plutôt que de casser la galerie
                logger.warning("Figure illisible %s/%s : %s", project_id, f['chemin'], erreur)
                continue
            images.append({
                'chemin': f['chemin'], 'taille': taille, 'empreinte': empreinte, 'dimensions': list(dimensions), 'date': f['date'],
                'url': f'/outputs/{project_id}/{f["chemin"]}',
                'vignette': f'/galerie/{project_id}/vignette/{f["chemin"]}',
            })
        elif f['chemin'].split('/')[0] in DOSSIERS_DOCUMENTS:
            documents.append({'chemin': f['chemin'], 'taille': f['taille'], 'url': f'/outputs/{project_id}/{f["chemin"]}'})

    resultat = classer(images)
    resultat['documents'] = sorted(documents, key=lambda d: d['chemin'])
    return jsonify(resultat)


@bp_galerie.route('/galerie/<project_id>/vignette/<path:chemin>')
@require_project_access(min_role='viewer')
def vignette_figure(project_id, chemin):
    """Vignette WebP (640 px de large) d'une figure du dossier des sorties."""
    if not chemin_sur(chemin) or not est_image(chemin):
        abort(404)
    fichier = next((f for f in _fichiers(project_id) if f['chemin'] == chemin), None)
    if fichier is None:
        abort(404)
    try:
        donnees = vignette(fichier['lire']())
    except Exception as erreur:
        logger.warning("Vignette impossible %s/%s : %s", project_id, chemin, erreur)
        abort(404)
    reponse = Response(donnees, mimetype='image/webp')
    reponse.headers['Cache-Control'] = 'private, max-age=3600'
    return reponse
