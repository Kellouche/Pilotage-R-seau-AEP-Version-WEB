"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : La simulation du cas normal d'un projet peut-elle servir de référence à une comparaison (ADR 0028) ?
        Elle doit exister, porter sur la demande du modèle, sans multiplicateur ni profil (ou sur le profil mesuré), et
        dater d'après le modèle et les données terrain actuels. Lecture seule.
"""

import logging
from pathlib import Path

from core.acces_projet import PROJETS_DEMONSTRATION
from core.auth_decorators import has_sufficient_role
from core.donnees_terrain import dossier_terrain
from core.epanet_patterns import PROFIL_MODELE
from core.results_manager import load_results
from core.results_manager_saas import get_results_manager_saas
from web_core.etat_resultats import decrire_resultats, fichier_local
from web_core.garde_simulation import simulation_en_cours

logger = logging.getLogger(__name__)

PROFILS_ORDINAIRES = (PROFIL_MODELE, 'MESURE')
SEUILS_ORDINAIRES = {'seuil': 20.0, 'seuil_max': 70.0, 'seuil_vitesse_min': 0.3, 'seuil_vitesse_max': 2.0}
_REGLAGES_TERRAIN = ('reglages_terrain.json', 'hourly_demand_pattern.csv')


def _lire(project_id, org) -> list:
    """[(résultats, fichier)] : les résultats affichés, puis le cas normal d'une comparaison de scénarios."""
    racine, lus = Path('projects') / project_id, []
    for dossier in (racine, racine / 'outputs' / 'scenarios' / 'NORMAL'):
        fichier = fichier_local(dossier)
        if fichier:
            try:
                lus.append((load_results(dossier, load_export=False), fichier))
            except Exception as erreur:   # fichier abîmé : la simulation est à refaire
                logger.warning("Résultats illisibles (%s) : %s", dossier, erreur)
    if not lus and org is not None:
        try:
            lus.append((get_results_manager_saas().load_results(org_id=str(org.id), project_id=project_id, load_export=False), None))
        except Exception as erreur:
            logger.info("Aucun résultat dans le stockage pour %s : %s", project_id, erreur)
    return lus


def _defaut(project_id, resultats, fichier, modele) -> str:
    """Pourquoi ces résultats ne sont pas ceux du cas normal actuel ; vide s'ils conviennent."""
    infos, meta = resultats.get('project_info') or {}, resultats.get('simulation_metadata') or {}
    if str(infos.get('scenario') or 'NORMAL').upper() != 'NORMAL':
        return 'La dernière simulation porte sur une autre demande que celle du modèle.'
    if meta.get('modification_debit'):
        return 'La dernière simulation contient une modification de débit.'
    if project_id in PROJETS_DEMONSTRATION:
        return ''   # réseau figé, livré avec ses résultats
    profil = str((meta.get('pattern') or {}).get('id') or '')
    if profil == 'BASE':
        return 'La dernière simulation date d\'une ancienne version du calcul.'
    if profil not in PROFILS_ORDINAIRES:
        return 'La dernière simulation utilise un autre profil de demande que celui du modèle.'
    if fichier is None:
        return ''
    modifie = infos.get('inp_mtime')
    if modifie and abs(Path(modele).stat().st_mtime - float(modifie)) > 1 or decrire_resultats(project_id, '').get('modele_remplace'):
        return 'Le modèle a changé depuis cette simulation.'
    dossier = dossier_terrain(Path('projects') / project_id)
    if any((dossier / nom).exists() and (dossier / nom).stat().st_mtime > fichier.stat().st_mtime for nom in _REGLAGES_TERRAIN):
        return 'Les données terrain ont changé depuis cette simulation.'
    return ''


def _reglages(seuils) -> dict:
    """Paramètres ordinaires de l'atelier ; les limites de pression et de vitesse restent celles du projet."""
    return {
        'scenario': 'normal', 'demand_profile': PROFIL_MODELE, 'duration': 24, 'time_step': 0, 'max_iterations': 5,
        'pressure_min': seuils['seuil'], 'pressure_max': seuils['seuil_max'], 'velocity_min': seuils['seuil_vitesse_min'],
        'velocity_max': seuils['seuil_vitesse_max'], 'skip_pdf_reports': True, 'modification_debit': None,
    }


def etat_reference(project_id, modele, org, role) -> dict:
    """{etat: valable | perimee | absente | en_cours, raison, date, seuil, pas_s, lancement}.

    « lancement » : None si l'utilisateur ne peut pas lancer la simulation, avec « empechement » pour le dire.
    """
    lus = _lire(project_id, org)
    defauts = [_defaut(project_id, r, f, modele) for r, f in lus]
    bon = defauts.index('') if '' in defauts else 0
    resultats = lus[bon][0] if lus else {}
    utilises = resultats.get('params_used') or {}
    seuils = {c: float(utilises[c]) if isinstance(utilises.get(c), (int, float)) else v for c, v in SEUILS_ORDINAIRES.items()}
    reponse = {
        'etat': 'absente' if not lus else 'perimee' if defauts[bon] else 'valable', 'raison': defauts[bon] if lus else '',
        'date': (resultats.get('project_info') or {}).get('timestamp'), 'seuil': seuils['seuil'],
        'pas_s': int(((resultats.get('simulation_metadata') or {}).get('pas_calcul') or {}).get('pas_s') or 0),
        'lancement': _reglages(seuils), 'empechement': '',
    }
    if project_id in PROJETS_DEMONSTRATION:
        reponse.update(lancement=None, empechement='Ce réseau de démonstration ne se calcule pas : copiez-le dans vos projets.')
    elif not has_sufficient_role(role or '', 'engineer'):
        reponse.update(lancement=None, empechement='Demandez à un ingénieur de votre organisation de lancer la simulation normale.')
    if simulation_en_cours(Path('projects') / project_id):
        reponse.update(etat='en_cours', raison='')
    return reponse
