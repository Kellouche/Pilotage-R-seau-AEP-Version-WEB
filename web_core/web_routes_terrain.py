"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-25
Objet : Données terrain d'un projet : lecture, aperçu de la comparaison avec EPANET (rien n'est
        enregistré), enregistrement et lecture d'un fichier de relevés. Règles : ADR 0010.
        Aperçu d'une modification de débit (ADR 0011).
        Cloisonnement multi-tenant : require_project_access (projet d'une autre organisation → 404).
"""

import logging
from pathlib import Path

from flask import Blueprint, jsonify, request

from core.auth_decorators import require_project_access
from core.calage_terrain import DELAI_APERCU_S, apercu_isole
from core.donnees_terrain import (
    DonneesInvalides,
    enregistrer,
    importer,
    inp_du_projet,
    lire,
    types_elements,
    valider,
)
from core.epanet_patterns import ScenarioInconnu
from core.modele_inp import profil_du_modele
from core.modification_debit import ModificationImpossible
from core.processus_epanet import ServeurOccupe, executer
from core.profils_demande import DemandeInvalide
from web_core.config_simulation import construire_config

logger = logging.getLogger(__name__)
bp_terrain = Blueprint('terrain', __name__)

TAILLE_MAX_IMPORT = 5 * 1024 * 1024


def _projet(project_id):
    """(dossier du projet, fichier .inp), ou (None, None) si le projet ou son modèle n'existe pas."""
    if project_id in ('', '.', '..') or '/' in project_id or '\\' in project_id:
        return None, None
    dossier = Path('projects') / project_id
    inp = inp_du_projet(dossier)
    return (dossier, inp) if inp else (None, None)


def _introuvable(project_id):
    return jsonify({'success': False, 'error': f'Projet « {project_id} » introuvable.'}), 404


def _calcul_impossible(project_id):
    logger.exception('Aperçu des données terrain impossible : %s', project_id)
    return jsonify({'success': False, 'error': 'EPANET n\'a pas pu calculer ce modèle.'}), 422


def _serveur_occupe():
    return jsonify({
        'success': False,
        'error': 'Le serveur traite déjà plusieurs réseaux. Réessayez dans une minute.',
    }), 503


def _refus(erreurs):
    return jsonify({'success': False, 'error': erreurs[0]['message'], 'erreurs': erreurs}), 400


@bp_terrain.route('/donnees_terrain/<project_id>', methods=['GET'])
@require_project_access(min_role='viewer')
def lire_donnees(project_id):
    """Relevés, gros consommateurs, profil et calage enregistrés, avec le profil du modèle."""
    dossier, inp = _projet(project_id)
    if inp is None:
        return _introuvable(project_id)
    return jsonify({'success': True, **lire(dossier, types_elements(inp)), 'profil_modele': profil_du_modele(inp)})


@bp_terrain.route('/donnees_terrain/<project_id>', methods=['POST'])
@require_project_access(min_role='engineer')
def enregistrer_donnees(project_id):
    """Remplace les données terrain du projet ; tout est refusé si une seule ligne est fausse. Un calage
    impossible n'est pas appliqué (calage_refuse donne la raison) mais les relevés sont gardés."""
    dossier, inp = _projet(project_id)
    if inp is None:
        return _introuvable(project_id)
    try:
        donnees = valider(request.get_json(silent=True), types_elements(inp))
    except DonneesInvalides as exc:
        return _refus(exc.erreurs)
    calage_refuse = None
    if donnees['caler']:
        try:
            calage = apercu_isole(inp, donnees)['calage']
        except ServeurOccupe:
            return _serveur_occupe()
        except Exception:
            return _calcul_impossible(project_id)
        if not calage['possible']:
            donnees['caler'], calage_refuse = False, calage['raison']
    enregistrer(dossier, donnees)
    return jsonify({'success': True, 'mesures': len(donnees['mesures']), 'calage_refuse': calage_refuse})


@bp_terrain.route('/donnees_terrain/<project_id>/apercu', methods=['POST'])
@require_project_access(min_role='viewer')
def apercu_donnees(project_id):
    """Relevés face au calcul du scénario normal, et coefficient de calage possible."""
    _, inp = _projet(project_id)
    if inp is None:
        return _introuvable(project_id)
    try:
        corps = request.get_json(silent=True)
        donnees = valider(corps, types_elements(inp))
    except DonneesInvalides as exc:
        return _refus(exc.erreurs)
    repere = corps.get('repere') if isinstance(corps, dict) else None
    if isinstance(repere, dict):
        donnees['repere'] = {c: str(repere.get(c) or '') for c in ('element', 'grandeur')}
    try:
        return jsonify({'success': True, **apercu_isole(inp, donnees)})
    except ServeurOccupe:
        return _serveur_occupe()
    except Exception:
        return _calcul_impossible(project_id)


@bp_terrain.route('/modification_debit/<project_id>/apercu', methods=['POST'])
@require_project_access(min_role='viewer')
def apercu_modification_debit(project_id):
    """Avant et après un débit ajouté ou retiré, avec les réglages de l'atelier : deux calculs EPANET."""
    _, inp = _projet(project_id)
    if inp is None:
        return _introuvable(project_id)
    try:
        config = construire_config(request.get_json(silent=True))
        if not config['modification_debit']:
            raise ModificationImpossible('Saisissez le débit à ajouter ou à retirer, en l/s.')
        recu = executer('apercu_debit', {'project_id': project_id, 'inp': str(inp), 'config': config}, delai_s=DELAI_APERCU_S)
    except (ModificationImpossible, ScenarioInconnu, DemandeInvalide) as exc:
        return jsonify({'success': False, 'error': str(exc)}), 400
    except ServeurOccupe:
        return _serveur_occupe()
    except Exception:
        return _calcul_impossible(project_id)
    if recu.get('refus'):   # réponse normale : la saisie est lisible, mais EPANET montre qu'elle est impossible
        return jsonify({'success': False, 'refus': recu['refus']})
    return jsonify({'success': True, **recu['bilan']})


@bp_terrain.route('/donnees_terrain/<project_id>/importer', methods=['POST'])
@require_project_access(min_role='engineer')
def importer_donnees(project_id):
    """Relevés lus dans un fichier CSV ou Excel ; l'utilisateur les enregistre ensuite."""
    _, inp = _projet(project_id)
    if inp is None:
        return _introuvable(project_id)
    fichier = request.files.get('fichier')
    if fichier is None or not fichier.filename:
        return _refus([{'element': '', 'message': 'Aucun fichier reçu.'}])
    contenu = fichier.read(TAILLE_MAX_IMPORT + 1)
    if len(contenu) > TAILLE_MAX_IMPORT:
        return _refus([{'element': '', 'message': 'Fichier trop lourd : 5 Mo au maximum.'}])
    try:
        return jsonify({'success': True, **importer(fichier.filename, contenu, types_elements(inp))})
    except ValueError as exc:
        return _refus([{'element': '', 'message': str(exc)}])
