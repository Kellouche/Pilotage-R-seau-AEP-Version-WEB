"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Demande d'un courriel à la fin du calcul en cours (règles et envoi : core/avis_fin.py). Le message part toujours à
        l'adresse du compte connecté, jamais à une adresse saisie.
"""

from pathlib import Path

from flask import Blueprint, jsonify, request
from flask_login import current_user

from core.auth_decorators import require_project_access
from core.avis_fin import avis_possible, demander, est_demande
from core.etat_calcul import lire_etat
from web_core.garde_simulation import simulation_en_cours

bp_avis = Blueprint('avis', __name__)


@bp_avis.route('/simulation/<project_id>/avis-fin', methods=['GET', 'POST'])
@require_project_access(min_role='viewer')
def avis_fin(project_id):
    """GET : ce que la page peut proposer. POST {voulu} : demande ou retrait pour le calcul en cours."""
    dossier = Path('projects') / project_id
    en_cours = simulation_en_cours(dossier)
    possible = avis_possible() and current_user.is_authenticated and bool(current_user.email_verified)
    if request.method == 'POST':
        voulu = (request.get_json(silent=True) or {}).get('voulu')
        if not isinstance(voulu, bool):
            return jsonify({'success': False, 'error': 'Demande invalide.'}), 400
        if not possible:
            return jsonify({'success': False, 'error': "L'envoi d'emails n'est pas disponible pour ce compte."}), 409
        if en_cours:
            demander(dossier, current_user.id, voulu)
            en_cours = simulation_en_cours(dossier)   # fini pendant l'enregistrement : la page l'affiche déjà
        if not en_cours:
            return jsonify({'success': False, 'error': 'Ce calcul est déjà terminé.'}), 409
    return jsonify({'success': True, 'en_cours': en_cours, 'job_id': lire_etat(dossier).get('job_id') if en_cours else None,
                    'possible': possible, 'demande': possible and en_cours and est_demande(dossier, current_user.id),
                    'adresse': current_user.email if possible else ''})
