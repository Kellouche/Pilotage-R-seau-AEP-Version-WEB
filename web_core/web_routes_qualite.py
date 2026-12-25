"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Page « Qualité du modèle » (Blueprint) :
        - GET /modele/<projet>          : page (constats, répartition par classe, carte) ;
        - GET /modele/<projet>/qualite  : analyse descriptive du fichier .inp (core/qualite_modele.py) ;
                                          ?constats=1 : les constats seuls (import, atelier) ;
        - POST /modele/<projet>/unites  : correction des unités confirmée par l'utilisateur, ou retour au
                                          fichier d'origine (core/correction_unites.py, core/versions_modele.py).
        Le modèle n'est jamais modifié sans cette confirmation, et l'original est conservé.
        Cloisonnement multi-tenant : require_project_access (projet d'une autre organisation → 404).
"""

from __future__ import annotations

import logging
import tempfile
from contextlib import contextmanager
from pathlib import Path

from flask import Blueprint, g, jsonify, render_template, request

from core.acces_projet import PROJETS_DEMONSTRATION
from core.auth_decorators import has_sufficient_role, require_project_access
from core.correction_unites import CorrectionImpossible, corriger, empreinte, proposer
from core.inp_parser import find_inp_file
from core.processus_epanet import ErreurTache, ServeurOccupe, executer
from core.project_manager_saas import get_project_manager_saas
from core.qualite_modele import analyser
from core.versions_modele import ModeleChange, derniere_operation, lire_original, remplacer
from web_core.garde_simulation import MESSAGE_DEJA_EN_COURS, simulation_en_cours

logger = logging.getLogger(__name__)

bp_qualite = Blueprint('qualite', __name__)


@contextmanager
def modele_du_projet(project_id: str):
    """Fichier .inp du projet : disque, sinon copie temporaire tirée du stockage de l'organisation ; None si absent."""
    chemin = find_inp_file(project_id)
    org = getattr(g, 'current_org', None)
    if chemin or org is None:
        yield chemin
        return
    contenu = None
    try:
        gestionnaire, org_id = get_project_manager_saas(), str(org.id)
        cles = gestionnaire.list_project_artifacts(org_id=org_id, project_id=project_id, prefix='data/')
        modeles = sorted(c for c in cles if c.endswith('.inp') and 'temp' not in c and 'future' not in c)
        if modeles:
            contenu = gestionnaire.get_project_artifact(org_id=org_id, project_id=project_id, artifact_path=modeles[0])
    except Exception as erreur:   # stockage indisponible : traité comme un modèle absent
        logger.warning("Lecture du modèle dans le stockage impossible (%s) : %s", project_id, erreur)
    if not contenu:
        yield None
        return
    with tempfile.TemporaryDirectory() as dossier:
        copie = Path(dossier) / 'modele.inp'
        copie.write_bytes(contenu)
        yield str(copie)


@bp_qualite.route('/modele/<project_id>')
@require_project_access(min_role='viewer')
def page_qualite(project_id):
    """Page « Qualité du modèle »."""
    projet = getattr(g, 'project', None)
    return render_template('qualite_modele.html', project_id=project_id,
                           nom_projet=getattr(projet, 'name', None) or project_id)


def _correction_possible(project_id: str, chemin: str) -> dict:
    """Corrections proposées pour ce fichier, droit de les appliquer et dernière opération consignée."""
    org = getattr(g, 'current_org', None)
    derniere = derniere_operation(str(org.id), project_id) if org else None
    actuelle = empreinte(Path(chemin).read_bytes())
    return {
        'propositions': proposer(chemin), 'empreinte': actuelle,
        'autorisee': bool(org) and project_id not in PROJETS_DEMONSTRATION
                     and has_sufficient_role(getattr(g, 'current_role', None), 'engineer'),
        'derniere': {
            'date': derniere['date'].isoformat(), 'original': derniere['details'].get('original'),
            'mode': derniere['details'].get('mode'), 'unite': derniere['details'].get('unite'),
            'grandeur': derniere['details'].get('grandeur'),
        } if derniere and derniere['corrige'] and derniere['details'].get('empreinte_apres') == actuelle else None,
    }


@bp_qualite.route('/modele/<project_id>/qualite')
@require_project_access(min_role='viewer')
def donnees_qualite(project_id):
    """Répartition des conduites par classe et constats sur les unités, lus dans le fichier du projet."""
    with modele_du_projet(project_id) as chemin:
        if not chemin:
            return jsonify({'success': False, 'error': 'Aucun fichier de modèle dans ce projet.'}), 404
        try:
            analyse = analyser(chemin)
            if not request.args.get('constats'):
                analyse['correction'] = _correction_possible(project_id, chemin)
        except (OSError, ValueError) as erreur:
            logger.warning("Analyse du modèle impossible (%s) : %s", project_id, erreur)
            return jsonify({'success': False, 'error': 'Le fichier du modèle est illisible.'}), 422
    if request.args.get('constats'):
        analyse = {'constats': analyse['constats']}
    return jsonify({'success': True, **analyse})


def _refus(message: str, code: int):
    return jsonify({'success': False, 'error': message}), code


@bp_qualite.route('/modele/<project_id>/unites', methods=['POST'])
@require_project_access(min_role='engineer')
def corriger_unites(project_id):
    """Applique une correction dont l'effet a été montré (« empreinte »), ou rétablit le fichier d'origine."""
    org = getattr(g, 'current_org', None)
    if org is None:
        return _refus('Aucune organisation active.', 403)
    if project_id in PROJETS_DEMONSTRATION:
        return _refus('Ce réseau de démonstration ne se modifie pas : copiez-le dans vos projets.', 403)
    corps = request.get_json(silent=True)
    corps = corps if isinstance(corps, dict) else {}
    mode, attendue, org_id = str(corps.get('mode') or ''), str(corps.get('empreinte') or ''), str(org.id)
    if simulation_en_cours(Path('projects') / project_id):
        return _refus(MESSAGE_DEJA_EN_COURS, 409)
    with modele_du_projet(project_id) as chemin:
        if not chemin:
            return _refus('Aucun fichier de modèle dans ce projet.', 404)
        sur_disque = find_inp_file(project_id) == chemin
        try:
            if empreinte(Path(chemin).read_bytes()) != attendue:
                raise ModeleChange(project_id)
            if mode == 'retablir':
                derniere = derniere_operation(org_id, project_id)
                if not derniere or not derniere['corrige'] or derniere['details'].get('empreinte_apres') != attendue:
                    return _refus('Aucun fichier d\'origine à rétablir.', 404)
                nom = derniere['details']['original']
                contenu = lire_original(project_id, org_id, nom, Path(chemin).parent.parent if sur_disque else None)
                if contenu is None:
                    return _refus('Le fichier d\'origine est introuvable.', 404)
                details = {'original': nom}
            else:
                contenu, details = corriger(chemin, mode, str(corps.get('unite') or ''))
                _verifier_par_epanet(contenu)
            remplacer(project_id, org_id, getattr(getattr(g, 'actor', None), 'id', None), Path(chemin), sur_disque, attendue,
                      contenu, details, retour=mode == 'retablir', adresse_ip=request.remote_addr)
        except ModeleChange:
            return _refus('Le modèle a changé depuis l\'affichage de cette page : rechargez-la.', 409)
        except CorrectionImpossible as erreur:
            return _refus(str(erreur), 400)
        except ServeurOccupe as erreur:
            return _refus(str(erreur), 503)
        except OSError as erreur:
            logger.error("Remplacement du modèle impossible (%s) : %s", project_id, erreur)
            return _refus('Le fichier du modèle n\'a pas pu être remplacé : réessayez dans un instant.', 503)
    return jsonify({'success': True})


def _verifier_par_epanet(contenu: bytes) -> None:
    """EPANET doit ouvrir le fichier corrigé avant qu'il ne remplace l'original."""
    with tempfile.TemporaryDirectory() as dossier:
        copie = Path(dossier) / 'modele.inp'
        copie.write_bytes(contenu)
        try:
            bilan = executer('preparer_projet', {'inp_source': str(copie), 'creer_disque': False})
        except ErreurTache as erreur:
            if erreur.type_erreur != 'ModeleRefuse':
                raise
            raise CorrectionImpossible(erreur.message_erreur) from erreur
    if bilan.get('avertissement_profils'):
        logger.warning("Modèle corrigé refusé par EPANET : %s", bilan['avertissement_profils'])
        raise CorrectionImpossible('EPANET n\'ouvre pas le modèle corrigé : rien n\'a été modifié.')
