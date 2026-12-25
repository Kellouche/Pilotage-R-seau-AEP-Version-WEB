"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-25
Objet : Présence des résultats d'un projet, indépendamment de l'état du dernier calcul. Permet à la
        page de résultats d'afficher les derniers résultats valides quand un calcul a échoué, a été
        interrompu ou n'a pas laissé de fichier d'état. Lecture seule, aucun calcul hydraulique ici.
"""
import logging
from pathlib import Path

from core.acces_projet import PROJETS_DEMONSTRATION
from core.auth_decorators import resolve_actor
from core.results_manager import RESULTS_CORE_FILE
from core.results_manager_saas import get_results_manager_saas
from core.versions_modele import derniere_operation

logger = logging.getLogger(__name__)

FICHIERS_RESULTATS = (RESULTS_CORE_FILE, 'results.json')
ETATS_SANS_ABOUTISSEMENT = {'error', 'failed', 'cancelled', 'interrupted'}


def fichier_local(dossier: Path):
    return next((dossier / nom for nom in FICHIERS_RESULTATS if (dossier / nom).exists()), None)


def _presents_dans_le_stockage(project_id: str) -> bool:
    _, org, _ = resolve_actor()
    if not org:
        return False
    gestionnaire = get_results_manager_saas()
    return any(
        gestionnaire.storage.exists(gestionnaire._build_results_key(str(org.id), project_id, nom))
        for nom in FICHIERS_RESULTATS
    )


def sans_resultats(project_id: str) -> bool:
    """Vrai si le projet n'a certainement aucun résultat : la page n'a pas à les demander."""
    return decrire_resultats(project_id, '')['resultats_disponibles'] is False


def _modele_remplace_depuis(project_id: str, local: Path) -> bool:
    """Vrai si les unités du modèle ont été corrigées, ou l'original rétabli, après ces résultats."""
    _, org, _ = resolve_actor()
    derniere = derniere_operation(str(org.id), project_id) if org else None
    return bool(derniere) and derniere['date'].timestamp() > local.stat().st_mtime


def decrire_resultats(project_id: str, statut: str) -> dict:
    """
    « resultats_disponibles » : des résultats sont lisibles pour ce projet (None si on ne peut pas le savoir).
    « resultats_anterieurs » : ils précèdent un dernier calcul qui n'a pas abouti.
    « modele_remplace » (présent seulement si vrai) : ils ont été calculés avant une correction des unités du modèle.
    """
    dossier = Path('projects') / project_id
    local = fichier_local(dossier)
    try:
        disponibles = bool(local) or _presents_dans_le_stockage(project_id)
    except Exception as exc:
        logger.warning("Présence des résultats de %s inconnue : %s", project_id, exc)
        disponibles = None

    anterieurs = bool(disponibles) and str(statut).lower() in ETATS_SANS_ABOUTISSEMENT
    if anterieurs and project_id in PROJETS_DEMONSTRATION:
        anterieurs = False  # aucun calcul n'y est lancé : un ancien état n'apprend rien au lecteur
    fichier_etat = dossier / 'simulation_status.json'
    if anterieurs and local and fichier_etat.exists():
        anterieurs = fichier_etat.stat().st_mtime >= local.stat().st_mtime
    try:
        remplace = bool(local) and _modele_remplace_depuis(project_id, local)
    except Exception as exc:
        logger.warning("Historique du modèle de %s inconnu : %s", project_id, exc)
        remplace = False
    return {'resultats_disponibles': disponibles, 'resultats_anterieurs': anterieurs, **({'modele_remplace': True} if remplace else {})}
