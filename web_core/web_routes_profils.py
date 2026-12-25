"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Profils de demande enregistrés d'un projet (ADR 0031) : ajouter, renommer, mettre à jour, supprimer. Leur lecture
        se fait avec le reste du modèle, par /get_simulation_profiles.
"""

from pathlib import Path

from flask import Blueprint, jsonify, request

from core.auth_decorators import require_project_access
from core.profils_demande import DemandeInvalide, ProfilAbsent, creer, lister, modifier, supprimer

bp_profils = Blueprint('profils_demande', __name__)


def _repondre(project_id, action):
    dossier = Path('projects') / project_id
    if not dossier.is_dir():
        return jsonify({'success': False, 'error': 'Projet non trouvé'}), 404
    try:
        return jsonify({'success': True, 'profil': action(dossier), 'profils': lister(dossier)})
    except ProfilAbsent as absent:
        return jsonify({'success': False, 'error': str(absent)}), 404
    except DemandeInvalide as refus:
        return jsonify({'success': False, 'error': str(refus)}), 400


@bp_profils.route('/profils_demande/<project_id>', methods=['POST'])
@require_project_access(min_role='engineer')
def creer_profil(project_id):
    """{nom, multiplicateur, courbe ou null} : enregistre un nouveau profil."""
    corps = request.get_json(silent=True)
    return _repondre(project_id, lambda dossier: creer(dossier, corps))


@bp_profils.route('/profils_demande/<project_id>/<identifiant>', methods=['PUT'])
@require_project_access(min_role='engineer')
def modifier_profil(project_id, identifiant):
    """Nouveau nom ou nouvelles valeurs ; ce qui n'est pas envoyé ne change pas."""
    corps = request.get_json(silent=True)
    return _repondre(project_id, lambda dossier: modifier(dossier, identifiant, corps))


@bp_profils.route('/profils_demande/<project_id>/<identifiant>', methods=['DELETE'])
@require_project_access(min_role='engineer')
def supprimer_profil(project_id, identifiant):
    """Retire le profil de la liste ; les calculs faits avec lui restent lisibles."""
    return _repondre(project_id, lambda dossier: supprimer(dossier, identifiant))
