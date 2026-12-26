"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-26
Date de modification : 2026-12-26
Objet : Page « Incendie » (Blueprint, ADR 0035) :
        - GET  /incendie/<projet>           : page ;
        - GET  /incendie/<projet>/reseau    : plan, points où placer un poteau, état de la simulation normale ;
        - GET  /incendie/<projet>/reference : état de la simulation normale seule (suivi de son calcul) ;
        - POST /incendie/<projet>/verifier  : débit disponible à chaque poteau et effet d'un incendie. Rien n'est écrit dans le projet.
        Cloisonnement multi-tenant : require_project_access (projet d'une autre organisation → 404).
"""

from __future__ import annotations

import logging

from flask import Blueprint, g, jsonify, render_template, request

from core.auth_decorators import require_project_access
from core.incendie import DEBIT_M3H, DEBITS_M3H, DUREE_H, DUREES_H, POTEAUX_MAX, PRESSION_M, PRESSIONS_M, jonctions
from web_core.web_routes_arret import calculer, reference_de, refus
from web_core.web_routes_qualite import modele_du_projet

logger = logging.getLogger(__name__)

bp_incendie = Blueprint('incendie', __name__)


@bp_incendie.route('/incendie/<project_id>')
@require_project_access(min_role='viewer')
def page_incendie(project_id):
    """Page « Incendie »."""
    projet = getattr(g, 'project', None)
    return render_template('incendie.html', project_id=project_id, nom_projet=getattr(projet, 'name', None) or project_id,
                           debit=DEBIT_M3H, debits=DEBITS_M3H, duree=DUREE_H, durees=DUREES_H, pression=PRESSION_M, pressions=PRESSIONS_M)


@bp_incendie.route('/incendie/<project_id>/reseau')
@require_project_access(min_role='viewer')
def reseau_du_projet(project_id):
    with modele_du_projet(project_id) as chemin:
        if not chemin:
            return refus('Aucun fichier de modèle dans ce projet.', 404)
        try:
            contenu = jonctions(chemin)
        except (OSError, ValueError) as erreur:
            logger.warning("Lecture du réseau impossible (%s) : %s", project_id, erreur)
            return refus('Le fichier du modèle est illisible.', 422)
        return jsonify({'success': True, **contenu, 'reference': reference_de(project_id, chemin), 'poteaux_max': POTEAUX_MAX})


@bp_incendie.route('/incendie/<project_id>/reference')
@require_project_access(min_role='viewer')
def reference_du_projet(project_id):
    with modele_du_projet(project_id) as chemin:
        if not chemin:
            return refus('Aucun fichier de modèle dans ce projet.', 404)
        return jsonify({'success': True, 'reference': reference_de(project_id, chemin)})


def _demande() -> dict:
    """Poteaux, besoin et heure demandés ; ValueError si l'un d'eux n'a pas de sens."""
    corps = request.get_json(silent=True)
    corps = corps if isinstance(corps, dict) else {}
    poteaux, debut, duree = corps.get('poteaux'), corps.get('debut'), corps.get('duree')
    if not isinstance(poteaux, list) or not poteaux or not all(isinstance(p, str) for p in poteaux):
        raise ValueError('Choisissez au moins un poteau.')
    if len(set(poteaux)) > POTEAUX_MAX:
        raise ValueError(f'Choisissez au plus {POTEAUX_MAX} poteaux à la fois.')
    if debut is not None and (type(debut) is not int or not 0 <= debut < 24):
        raise ValueError('L\'incendie commence à une heure de la journée, de 0 à 23.')
    if type(duree) is not int or not DUREES_H[0] <= duree <= DUREES_H[1]:
        raise ValueError(f'L\'incendie dure de {DUREES_H[0]} à {DUREES_H[1]} heures.')
    lus = {}
    for cle, (mini, maxi), nom, unite in (('debit', DEBITS_M3H, 'Le débit', 'm³/h'), ('pression', PRESSIONS_M, 'La pression à garder', 'm')):
        valeur = corps.get(cle)
        if type(valeur) not in (int, float) or not mini <= valeur <= maxi:   # NaN n'est dans aucun intervalle
            raise ValueError(f'{nom} doit être compris entre {mini} et {maxi} {unite}.')
        lus[cle] = float(valeur)
    return {'poteaux': poteaux, 'debut': debut, 'duree': duree, **lus}


@bp_incendie.route('/incendie/<project_id>/verifier', methods=['POST'])
@require_project_access(min_role='viewer')
def verifier_poteaux(project_id):
    try:
        demande = _demande()
    except ValueError as erreur:
        return refus(str(erreur), 400)
    return calculer(project_id, demande, tache='incendie', echec='Le calcul de l\'incendie a échoué.',
                    trop_long='Le calcul est trop long ou s\'est interrompu. Choisissez moins de poteaux.')
