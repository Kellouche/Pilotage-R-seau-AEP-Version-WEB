"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-24
Objet : Publication des résultats d'un calcul dans l'espace de l'organisation, que lisent les pages.
        Tout calcul (simple, comparaison, détaillé) publie avant d'annoncer sa fin : sinon la page
        ouvre le résultat du calcul précédent.
"""

import logging
import re
from pathlib import Path

from sqlalchemy import select

from core.project_manager_saas import get_project_manager_saas
from core.results_manager import RESULTS_CORE_FILE, RESULTS_EXPORT_FILE

logger = logging.getLogger("hydropilot.tasks")

# Sorties réécrites à chaque calcul, une par source : le nombre de sources change d'un calcul à l'autre.
PAR_SOURCE = re.compile(r"^outputs/(cartes/(branches_critiques_.*_source_|carte_profils_chute_pression_)"
                        r"|courbes/pression_vitesse/(profils_chute_pression_source_|profil_pdc_))")


def organisation_du_projet(project_id: str) -> str | None:
    """Organisation propriétaire, ou None (projet local, base absente)."""
    from core.database import get_db_session
    from core.models import Project
    try:
        with get_db_session() as session:
            org_id = session.execute(
                select(Project.org_id).where((Project.slug == project_id) | (Project.id == project_id))
            ).scalar_one_or_none()
            return str(org_id) if org_id else None
    except Exception as exc:
        logger.warning("Organisation du projet %s inconnue : %s", project_id, exc)
        return None


def publier_resultats(project_id: str, dossier: Path) -> bool:
    """Copie les résultats du dossier du projet. Un échec est levé : annoncer un calcul terminé
    alors que la page montrerait le précédent serait faux."""
    org_id = organisation_du_projet(project_id)
    if org_id is None:
        return False
    gestionnaire = get_project_manager_saas()
    # Séries d'abord : le fichier principal, lu en premier par les pages, n'arrive qu'à la fin.
    for nom in (RESULTS_EXPORT_FILE, RESULTS_CORE_FILE):
        fichier = Path(dossier) / nom
        if fichier.exists():
            gestionnaire.put_project_artifact(org_id, project_id, nom, fichier.read_bytes(), 'application/json')
        elif nom == RESULTS_EXPORT_FILE and gestionnaire.artifact_exists(org_id, project_id, nom):
            # Sans séries, celles d'un autre calcul ne doivent pas être fusionnées avec celui-ci.
            gestionnaire.storage.delete(gestionnaire.storage.build_key(org_id, project_id, nom))
    return True


def _retirer_sources_disparues(gestionnaire, org_id: str, project_id: str, dossier: Path) -> None:
    """Sorties d'une source absente de ce calcul : la galerie les montrerait à côté des nouvelles (ADR 0021)."""
    for chemin in gestionnaire.list_project_artifacts(org_id, project_id, 'outputs'):
        if PAR_SOURCE.match(chemin) and not (Path(dossier) / chemin).exists():
            gestionnaire.storage.delete(gestionnaire.storage.build_key(org_id, project_id, chemin))


def publier_annexes(project_id: str, dossier: Path) -> None:
    """Sorties (cartes, courbes, scénarios) et état du calcul ; un échec est signalé, sans plus."""
    org_id = organisation_du_projet(project_id)
    if org_id is None:
        return
    gestionnaire = get_project_manager_saas()
    try:
        gestionnaire.sync_local_directory_to_storage(org_id, project_id, Path(dossier) / 'outputs', 'outputs')
        if (Path(dossier) / 'outputs/courbes/pression_vitesse/profils_chute_pression_ensemble.csv').exists():
            _retirer_sources_disparues(gestionnaire, org_id, project_id, dossier)
        etat = Path(dossier) / 'simulation_status.json'
        if etat.exists():
            gestionnaire.put_project_artifact(org_id, project_id, etat.name, etat.read_bytes(), 'application/json')
    except Exception as exc:
        logger.warning("Copie des sorties de %s dans l'espace de l'organisation incomplète : %s", project_id, exc)
