"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-26
Objet : Page « Arrêt d'ouvrage » (Blueprint, ADR 0028) :
        - GET  /arret/<projet>           : page ;
        - GET  /arret/<projet>/ouvrages  : ouvrages qui peuvent être arrêtés et état de la simulation normale ;
        - GET  /arret/<projet>/reference : état de la simulation normale seule (suivi de son calcul) ;
        - POST /arret/<projet>/comparer  : comparaison sans et avec l'arrêt ;
        - POST /arret/<projet>/creneaux  : le même arrêt commencé à d'autres heures, par lots. Rien n'est écrit dans le projet.
        Cloisonnement multi-tenant : require_project_access (projet d'une autre organisation → 404).
"""

from __future__ import annotations

import logging
from pathlib import Path

from flask import Blueprint, g, jsonify, render_template, request

from core.arret_ouvrage import DUREE_MAX_H, OUVRAGES_MAX, TYPES, inventaire
from core.auth_decorators import require_project_access
from core.donnees_terrain import lire, types_elements
from core.processus_epanet import ErreurTache, ProcessusInterrompu, ServeurOccupe, executer
from web_core.reference_normale import etat_reference
from web_core.web_routes_qualite import modele_du_projet

logger = logging.getLogger(__name__)

bp_arret = Blueprint('arret', __name__)

DELAI_S = 170
TYPES_A_CRENEAU = ('travaux', 'entretien')   # une panne ou une source perdue ne choisit pas son heure
# Erreurs dont le message s'adresse à l'utilisateur ; les autres restent dans le journal.
ERREURS_EXPLIQUEES = ('ArretImpossible', 'ErreurCalculEpanet', 'ModeleRefuse', 'CalageImpossible')


def refus(message: str, code: int, **extra):
    return jsonify({'success': False, 'error': message, **extra}), code


def reference_de(project_id, chemin) -> dict:
    return etat_reference(project_id, chemin, getattr(g, 'current_org', None), getattr(g, 'current_role', None))


@bp_arret.route('/arret/<project_id>')
@require_project_access(min_role='viewer')
def page_arret(project_id):
    """Page « Arrêt d'ouvrage »."""
    projet = getattr(g, 'project', None)
    return render_template('arret_ouvrage.html', project_id=project_id, nom_projet=getattr(projet, 'name', None) or project_id)


@bp_arret.route('/arret/<project_id>/ouvrages')
@require_project_access(min_role='viewer')
def ouvrages_du_projet(project_id):
    with modele_du_projet(project_id) as chemin:
        if not chemin:
            return refus('Aucun fichier de modèle dans ce projet.', 404)
        try:
            contenu = inventaire(chemin)
        except (OSError, ValueError) as erreur:
            logger.warning("Lecture des ouvrages impossible (%s) : %s", project_id, erreur)
            return refus('Le fichier du modèle est illisible.', 422)
        return jsonify({'success': True, **contenu, 'reference': reference_de(project_id, chemin), 'ouvrages_max': OUVRAGES_MAX})


@bp_arret.route('/arret/<project_id>/reference')
@require_project_access(min_role='viewer')
def reference_du_projet(project_id):
    with modele_du_projet(project_id) as chemin:
        if not chemin:
            return refus('Aucun fichier de modèle dans ce projet.', 404)
        return jsonify({'success': True, 'reference': reference_de(project_id, chemin)})


def _demande() -> dict:
    """Type, ouvrages et période demandés ; ValueError si l'un d'eux n'a pas de sens."""
    corps = request.get_json(silent=True)
    corps = corps if isinstance(corps, dict) else {}
    ouvrages, debut, duree = corps.get('ouvrages'), corps.get('debut'), corps.get('duree')
    if corps.get('type') not in TYPES:
        raise ValueError('Choisissez un type d\'arrêt.')
    if not isinstance(ouvrages, list) or not ouvrages or not all(isinstance(o, str) for o in ouvrages):
        raise ValueError('Choisissez au moins un ouvrage.')
    if type(debut) is not int or not 0 <= debut < 24 or type(duree) is not int or not 1 <= duree <= DUREE_MAX_H:
        raise ValueError(f'L\'arrêt commence à une heure de la journée et dure de 1 à {DUREE_MAX_H} heures.')
    creneaux = corps.get('creneaux') == 'auto' and corps['type'] in TYPES_A_CRENEAU
    return {'type': corps['type'], 'ouvrages': ouvrages, 'debut': debut, 'duree': duree, 'creneaux': creneaux}


def _heures_de_debut(demande) -> list:
    """Heures de début encore à calculer ; ValueError si la liste n'a pas de sens."""
    heures = request.get_json(silent=True).get('heures')
    if demande['type'] not in TYPES_A_CRENEAU:
        raise ValueError('Le meilleur créneau ne concerne que les arrêts prévus.')
    if not isinstance(heures, list) or not heures or not all(type(h) is int and 0 <= h < 24 for h in heures) or len(set(heures)) < len(heures):
        raise ValueError('Indiquez les heures de début à calculer, de 0 à 23.')
    return heures


@bp_arret.route('/arret/<project_id>/comparer', methods=['POST'])
@require_project_access(min_role='viewer')
def comparer_arret(project_id):
    try:
        demande = _demande()
    except ValueError as erreur:
        return refus(str(erreur), 400)
    return calculer(project_id, demande)


@bp_arret.route('/arret/<project_id>/creneaux', methods=['POST'])
@require_project_access(min_role='viewer')
def creneaux_arret(project_id):
    """Une partie des heures demandées, dans l'ordre : la page redemande les autres jusqu'à la dernière."""
    try:
        demande = _demande()
        heures = _heures_de_debut(demande)
    except ValueError as erreur:
        return refus(str(erreur), 400)
    return calculer(project_id, {**demande, 'heures': heures})


def calculer(project_id, demande, tache='arret_ouvrage', echec='Le calcul de cet arrêt a échoué.',
             trop_long='Le calcul de cet arrêt est trop long ou s\'est interrompu. Choisissez moins d\'ouvrages ou une période plus courte.'):
    """Calcul EPANET dans un processus à part ; la simulation normale doit être valable. Sert aussi à la page « Incendie »."""
    with modele_du_projet(project_id) as chemin:
        if not chemin:
            return refus('Aucun fichier de modèle dans ce projet.', 404)
        reference = reference_de(project_id, chemin)
        if reference['etat'] != 'valable':
            return refus('Il manque une simulation normale valable.', 409, reference=reference)
        try:
            modele = str(Path(chemin).resolve())
            donnees = lire(Path('projects') / project_id, types_elements(modele))
            resultat = executer(tache, {**demande, 'inp': modele, 'donnees': donnees, 'seuil': reference['seuil'], 'pas_s': reference['pas_s']}, delai_s=DELAI_S)
        except ServeurOccupe as erreur:
            return refus(str(erreur), 503)
        except ErreurTache as erreur:
            if erreur.type_erreur not in ERREURS_EXPLIQUEES:
                logger.error("Calcul « %s » impossible (%s) : %s %s", tache, project_id, erreur.type_erreur, erreur.message_erreur)
                return refus(echec, 500)
            return refus(erreur.message_erreur, 422)
        except ProcessusInterrompu:
            return refus(trop_long, 503)
        except (OSError, ValueError) as erreur:
            logger.error("Calcul « %s » impossible (%s) : %s", tache, project_id, erreur)
            return refus('Le fichier du modèle est illisible.', 422)
    return jsonify({'success': True, **resultat})
