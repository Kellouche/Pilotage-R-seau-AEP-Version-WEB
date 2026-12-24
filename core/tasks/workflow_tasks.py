"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-24
Objet : Lancement en arrière-plan de la comparaison des 4 scénarios et du calcul détaillé, chacun dans
        son propre processus. Un arrêt ou un échec rend au projet les résultats qu'il avait avant.
"""

import logging
import shutil
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from core.app_config import BaseConfig
from core.etat_calcul import ecrire_etat, lire_etat, remplacer_fichier
from core.journalisation import suivre_travail
from core.modele_inp import MODELE_CALCUL
from core.processus_epanet import CalculAnnule, ErreurTache, executer_suivi
from core.publication_resultats import publier_annexes, publier_resultats
from core.results_manager import RESULTS_CORE_FILE, RESULTS_EXPORT_FILE

logger = logging.getLogger("hydropilot.tasks")

FICHIERS_RESULTATS = (RESULTS_CORE_FILE, RESULTS_EXPORT_FILE, MODELE_CALCUL)


def _copier(source: Path, cible: Path) -> None:
    temporaire = cible.with_name(cible.name + '.tmp')
    shutil.copy2(source, temporaire)
    remplacer_fichier(temporaire, cible)


def _rendre_resultats(sauvegarde: Path, dossier: Path) -> None:
    """Remet les résultats d'avant le calcul ; ceux d'un calcul incomplet ne doivent pas rester."""
    for nom in FICHIERS_RESULTATS:
        try:
            if (sauvegarde / nom).exists():
                _copier(sauvegarde / nom, dossier / nom)
            else:
                (dossier / nom).unlink(missing_ok=True)
        except OSError as exc:
            logger.error("Résultats précédents non rétablis (%s) : %s", dossier / nom, exc)


@suivre_travail
def executer_calcul(
    job_id: str,
    tache: str,
    project_id: str,
    arguments: dict[str, Any],
    etat_final: Callable[[dict[str, Any]], dict[str, Any]],
    etat_commun: dict[str, Any] | None = None,
    nb_calculs: int = 1,
    a_supprimer: str | None = None,
) -> None:
    dossier = Path('projects') / project_id

    def annule() -> bool:
        # Un état illisible n'est pas une demande d'arrêt ; un autre job_id signale un calcul plus récent.
        etat = lire_etat(dossier)
        return bool(etat) and (etat.get('status') == 'cancelled' or etat.get('job_id') != job_id)

    def publier(**etat) -> None:
        if not annule():
            ecrire_etat(dossier, {
                'job_id': job_id, **etat, **(etat_commun or {}),
                'updated_at': datetime.now(timezone.utc).isoformat(),
            })

    with tempfile.TemporaryDirectory(prefix='hp_sauvegarde_', ignore_cleanup_errors=True) as temporaire:
        sauvegarde = Path(temporaire)
        try:
            for nom in FICHIERS_RESULTATS:
                if (dossier / nom).exists():
                    shutil.copy2(dossier / nom, sauvegarde / nom)
        except OSError as exc:
            logger.exception("Sauvegarde des résultats de %s impossible", project_id)
            publier(status='error', progress=0, message=f'Calcul non lancé : {exc}', error=str(exc))
            return
        try:
            resultat = executer_suivi(
                tache,
                {'project_id': project_id, **arguments},
                sur_progression=lambda p, m: publier(status='running', progress=max(1, min(99, p)), message=m),
                annule=annule,
                delai_s=BaseConfig.DELAI_SIMULATION_S * nb_calculs,
            )
            if annule():
                raise CalculAnnule("Calcul arrêté à la demande.")
            publier_resultats(project_id, dossier)
            publier(progress=100, **etat_final(resultat))
        except CalculAnnule:
            logger.info("Calcul %s arrêté (projet=%s)", tache, project_id)
            _rendre_resultats(sauvegarde, dossier)
            return
        except Exception as exc:
            logger.exception("Échec du calcul %s (projet=%s)", tache, project_id)
            _rendre_resultats(sauvegarde, dossier)
            detail = (exc.message_erreur if isinstance(exc, ErreurTache) else str(exc))[:300]
            publier(status='error', progress=0, message=f'Erreur de calcul : {detail}', error=detail)
            return
    publier_annexes(project_id, dossier)
    if a_supprimer:
        Path(a_supprimer).unlink(missing_ok=True)


def lancer_en_arriere_plan(tache: str, project_id: str, message_initial: str, **options) -> str:
    """Marque le projet « en cours », lance le calcul dans un thread et retourne son identifiant."""
    job_id = f'{tache}-{uuid.uuid4().hex}'
    ecrire_etat(Path('projects') / project_id, {
        'job_id': job_id, 'status': 'running', 'progress': 0, 'message': message_initial,
        **(options.get('etat_commun') or {}),
    })
    logger.info("Calcul %s lancé (projet=%s, job=%s)", tache, project_id, job_id)
    threading.Thread(target=executer_calcul, args=(job_id, tache, project_id), kwargs=options, daemon=True).start()
    return job_id
