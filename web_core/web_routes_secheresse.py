"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-26
Date de modification : 2026-12-26
Objet : Page « Sécheresse » (Blueprint, ADR 0037) :
        - GET  /secheresse/<projet>           : page ;
        - GET  /secheresse/<projet>/reseau    : plan, points où un apport peut arriver, état de la simulation normale ;
        - GET  /secheresse/<projet>/reference : état de la simulation normale seule (suivi de son calcul) ;
        - POST /secheresse/<projet>/sources   : sources du réseau et eau donnée un jour normal ;
        - POST /secheresse/<projet>/calculer  : effet du manque d'eau et des réponses. Rien n'est écrit dans le projet.
        Cloisonnement multi-tenant : require_project_access (projet d'une autre organisation → 404).
"""

from __future__ import annotations

import logging

from flask import Blueprint, g, jsonify, render_template, request

from core.auth_decorators import require_project_access
from core.incendie import jonctions
from core.secheresse import MANQUE_DEPART, MANQUES, VOLUMES_M3
from web_core.web_routes_arret import calculer, reference_de, refus
from web_core.web_routes_qualite import modele_du_projet

logger = logging.getLogger(__name__)

bp_secheresse = Blueprint('secheresse', __name__)

ECHEC = 'Le calcul de la sécheresse a échoué.'
TROP_LONG = 'Le calcul est trop long ou s\'est interrompu. Réessayez dans un moment.'


@bp_secheresse.route('/secheresse/<project_id>')
@require_project_access(min_role='viewer')
def page_secheresse(project_id):
    """Page « Sécheresse »."""
    projet = getattr(g, 'project', None)
    return render_template('secheresse.html', project_id=project_id, nom_projet=getattr(projet, 'name', None) or project_id,
                           manques=MANQUES, manque=MANQUE_DEPART, volumes=VOLUMES_M3)


@bp_secheresse.route('/secheresse/<project_id>/reseau')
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
        return jsonify({'success': True, **contenu, 'reference': reference_de(project_id, chemin)})


@bp_secheresse.route('/secheresse/<project_id>/reference')
@require_project_access(min_role='viewer')
def reference_du_projet(project_id):
    with modele_du_projet(project_id) as chemin:
        if not chemin:
            return refus('Aucun fichier de modèle dans ce projet.', 404)
        return jsonify({'success': True, 'reference': reference_de(project_id, chemin)})


@bp_secheresse.route('/secheresse/<project_id>/sources', methods=['POST'])
@require_project_access(min_role='viewer')
def sources_du_projet(project_id):
    return calculer(project_id, {}, tache='secheresse_sources', echec='La lecture des sources a échoué.', trop_long=TROP_LONG)


def _demande() -> dict:
    """Sources, manque et apport demandés ; ValueError si l'un d'eux n'a pas de sens."""
    corps = request.get_json(silent=True)
    corps = corps if isinstance(corps, dict) else {}
    sources, manque, plafond, apport = corps.get('sources'), corps.get('manque'), corps.get('plafond', False), corps.get('apport')
    if not isinstance(sources, list) or not sources or not all(isinstance(s, str) for s in sources):
        raise ValueError('Choisissez au moins une source.')
    if type(manque) is not int or manque not in MANQUES:
        raise ValueError(f'Le manque d\'eau est de {", ".join(str(m) for m in MANQUES[:-1])} ou {MANQUES[-1]} %.')
    if type(plafond) is not bool:
        raise ValueError('Dites si les autres sources peuvent donner davantage.')
    if apport is not None:
        volume = apport.get('volume') if isinstance(apport, dict) else None
        if not isinstance(apport, dict) or not isinstance(apport.get('point'), str) or not apport['point']:
            raise ValueError('Choisissez le point où l\'apport arrive.')
        if type(volume) not in (int, float) or not VOLUMES_M3[0] <= volume <= VOLUMES_M3[1]:   # NaN n'est dans aucun intervalle
            raise ValueError('Le volume du nouvel apport doit être compris entre 1 et 1 000 000 m³ par jour.')
        apport = {'point': apport['point'], 'volume': float(volume)}
    return {'sources': sources, 'manque': manque, 'plafond': plafond, 'apport': apport}


@bp_secheresse.route('/secheresse/<project_id>/calculer', methods=['POST'])
@require_project_access(min_role='viewer')
def calculer_secheresse(project_id):
    try:
        demande = _demande()
    except ValueError as erreur:
        return refus(str(erreur), 400)
    return calculer(project_id, demande, tache='secheresse', echec=ECHEC, trop_long=TROP_LONG)
