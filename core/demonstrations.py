"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-22
Objet : Catalogue des projets de démonstration (noms affichés et fichiers modèles),
        comptage en mémoire des nœuds et conduites (invalide si le fichier change),
        lecture tolérante du dernier résultat et nommage des copies par organisation.
        Aucun chiffre figé ; l'absence d'une démonstration est normale et ignorée.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from sqlalchemy import select

from core.acces_projet import PROJETS_DEMONSTRATION
from core.database import get_db_session
from core.inp_parser import parse_inp_file
from core.models import Project
from core.results_manager import ResultsNotFoundError, load_results

logger = logging.getLogger(__name__)

CATALOGUE_DEMONSTRATIONS: dict[str, dict[str, str]] = {
    'SC2026-Base': {
        'nom': 'Réseau SC2026',
        'fichier': 'SC2026-Base.inp',
    },
    'demo-model': {
        'nom': 'Réseau modèle',
        'fichier': 'Test_1.inp',
    },
}

# Cache mémoire : {chemin_resolu: (mtime_ns, taille, nb_noeuds, nb_conduites)}
_CACHE_COMPTAGE: dict[str, tuple[int, int, int, int]] = {}


def compter_composants_modele(chemin_inp: Path) -> tuple[int, int]:
    """Compte les nœuds et conduites d'un .inp, avec mise en cache tant que le fichier ne change pas."""
    stat = chemin_inp.stat()
    cle = str(chemin_inp.resolve())
    entree = _CACHE_COMPTAGE.get(cle)
    if entree and entree[0] == stat.st_mtime_ns and entree[1] == stat.st_size:
        return entree[2], entree[3]
    nodes, links, _ = parse_inp_file(str(chemin_inp))
    nb_noeuds, nb_conduites = len(nodes), len(links)
    _CACHE_COMPTAGE[cle] = (stat.st_mtime_ns, stat.st_size, nb_noeuds, nb_conduites)
    return nb_noeuds, nb_conduites


def _lire_resume_resultats(dossier: Path) -> tuple[str, str]:
    """Lit le statut et la date du dernier calcul ; « non simulé » si absent ou illisible."""
    try:
        results = load_results(dossier, load_export=False)
        status = results.get('summary', {}).get('overall_status', 'NEW') or 'NEW'
        date = results.get('project_info', {}).get('timestamp', '') or ''
        return str(status), str(date)
    except ResultsNotFoundError:
        return 'non simulé', ''
    except Exception as exc:
        logger.warning("Résultats illisibles pour %s : %s", dossier.name, exc)
        return 'non simulé', ''


def obtenir_demonstration(project_id: str, racine_projets: str = 'projects') -> dict[str, Any] | None:
    """Métadonnées et chemin du modèle d'une démonstration présente sur disque, ou None."""
    if project_id not in PROJETS_DEMONSTRATION:
        return None
    info = CATALOGUE_DEMONSTRATIONS.get(project_id)
    if not info:
        return None
    dossier = Path(racine_projets) / project_id
    chemin_modele = dossier / 'data' / info['fichier']
    if not dossier.is_dir() or not chemin_modele.is_file():
        return None
    return {
        'id': project_id,
        'nom': info['nom'],
        'fichier': info['fichier'],
        'dossier': dossier,
        'chemin_modele': chemin_modele,
    }


def lister_demonstrations(racine_projets: str = 'projects') -> list[dict[str, Any]]:
    """Liste des démonstrations présentes sur disque avec statut, date et comptages mesurés."""
    resultats = []
    for demo_id in PROJETS_DEMONSTRATION:
        demo = obtenir_demonstration(demo_id, racine_projets=racine_projets)
        if not demo:
            continue
        status, date = _lire_resume_resultats(demo['dossier'])
        try:
            nb_noeuds, nb_conduites = compter_composants_modele(demo['chemin_modele'])
        except Exception as exc:
            logger.warning("Comptage impossible pour la démonstration %s : %s", demo_id, exc)
            nb_noeuds, nb_conduites = None, None
        resultats.append({
            'id': demo['id'],
            'name': demo['nom'],
            'status': status,
            'date': date,
            'nodes_count': nb_noeuds,
            'pipes_count': nb_conduites,
            'demonstration': True,
        })
    return resultats


def nom_copie_demonstration(nom_affiche: str, org_id: Any) -> str:
    """Nom de la copie dans l'organisation : « <nom> — copie », puis « — copie 2 », etc."""
    with get_db_session() as session:
        existants = set(
            session.execute(
                select(Project.name).where(Project.org_id == org_id)
            ).scalars().all()
        )
    base = f"{nom_affiche} — copie"
    if base not in existants:
        return base
    numero = 2
    while f"{base} {numero}" in existants:
        numero += 1
    return f"{base} {numero}"
