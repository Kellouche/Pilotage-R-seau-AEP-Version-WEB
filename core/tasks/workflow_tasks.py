"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-25
Objet : Lancement en arrière-plan de la comparaison des profils de demande et du calcul détaillé, chacun dans
        son propre processus, par le site ou par le worker (CALCULS_PAR_WORKER). Un arrêt ou un échec rend au projet les résultats qu'il avait avant.
"""

import logging
import shutil
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import select

from core.app_config import BaseConfig, get_config
from core.avis_fin import avertir_fin
from core.database import get_db_session
from core.etat_calcul import ecrire_etat, lire_etat, remplacer_fichier
from core.jobs import create_job
from core.journalisation import suivre_travail
from core.modele_inp import MODELE_CALCUL
from core.models import Job, Project
from core.processus_epanet import CalculAnnule, ErreurTache, executer_suivi
from core.publication_resultats import publier_annexes, publier_resultats
from core.results_manager import RESULTS_CORE_FILE, RESULTS_EXPORT_FILE

logger = logging.getLogger("hydropilot.tasks")

FICHIERS_RESULTATS = (RESULTS_CORE_FILE, RESULTS_EXPORT_FILE, MODELE_CALCUL)


def _etat_comparaison(resultat: dict[str, Any], arguments: dict[str, Any]) -> dict[str, Any]:
    workflow = resultat['workflow_auto']
    ex_aequo = workflow['worst_scenarios_ex_aequo']
    noms = workflow.get('noms') or {}
    pire = noms.get(workflow['worst_scenario'], workflow['worst_scenario'])
    note = f" Ex aequo : {', '.join(noms.get(c, c) for c in ex_aequo)}." if len(ex_aequo) > 1 else ''
    return {
        'status': 'awaiting_confirmation',
        'message': f"Comparaison terminée. Profil le plus défavorable : {pire}.{note}",
        'results': resultat,
    }


def _etat_calcul_detaille(resultat: dict[str, Any], arguments: dict[str, Any]) -> dict[str, Any]:
    noms = (resultat.get('workflow_auto') or {}).get('noms') or {}
    return {
        'status': 'completed',
        'message': f"Calcul détaillé terminé. Profil de demande : {noms.get(arguments['scenario'], arguments['scenario'])}.",
        'results': resultat,
    }


# Ce que la page affiche à la fin de chaque calcul ; les clés sont aussi les types de travaux du worker.
ETATS_FINAUX = {'comparaison': _etat_comparaison, 'calcul_detaille': _etat_calcul_detaille}
STATUT_EN_BASE = {'awaiting_confirmation': 'completed', 'error': 'failed'}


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


def _noter_en_base(job_id: str, etat: dict[str, Any]) -> None:
    """Avancement et signe de vie du travail confié au worker ; un travail annulé le reste."""
    with get_db_session() as session:
        travail = session.get(Job, job_id)
        if travail is None or travail.status == 'cancelled':
            return
        travail.status = STATUT_EN_BASE.get(etat['status'], etat['status'])
        travail.progress, travail.message = etat['progress'], str(etat['message'])[:255]
        travail.error_message = etat.get('error')
        travail.updated_at = datetime.now(timezone.utc)
        session.commit()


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
    en_base: bool = False,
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
            if en_base:
                try:
                    _noter_en_base(job_id, etat)
                except Exception as exc:   # la base peut manquer un instant : le calcul continue, le fichier d'état fait foi
                    logger.warning("Avancement du travail %s non noté en base : %s", job_id, exc)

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
            final = etat_final(resultat)
            publier(progress=100, **final)
            avertir_fin(project_id, job_id, 'comparaison' if final['status'] == 'awaiting_confirmation' else 'termine')
        except CalculAnnule:
            logger.info("Calcul %s arrêté (projet=%s)", tache, project_id)
            _rendre_resultats(sauvegarde, dossier)
            avertir_fin(project_id, job_id, None)
            return
        except Exception as exc:
            logger.exception("Échec du calcul %s (projet=%s)", tache, project_id)
            _rendre_resultats(sauvegarde, dossier)
            detail = (exc.message_erreur if isinstance(exc, ErreurTache) else str(exc))[:300]
            publier(status='error', progress=0, message=f'Erreur de calcul : {detail}', error=detail)
            avertir_fin(project_id, job_id, 'echec')
            return
    publier_annexes(project_id, dossier)
    if a_supprimer:
        Path(a_supprimer).unlink(missing_ok=True)


def _confier_au_worker(tache: str, project_id: str, options: dict[str, Any]) -> str | None:
    """Dépose le calcul dans la file du worker ; None si ce n'est pas possible : le site le mène alors lui-même."""
    dossier, job_id = Path('projects') / project_id, str(uuid.uuid4())
    try:
        with get_db_session() as session:
            projet = session.execute(select(Project).where(Project.slug == project_id)).scalars().first()
            if projet is None:
                return None
            # L'état d'abord : le worker peut prendre le travail dès qu'il est en base, et s'arrête si l'état en désigne un autre.
            ecrire_etat(dossier, {
                'job_id': job_id, 'status': 'running', 'progress': 0, 'en_attente': True,
                'message': "En attente d'un calculateur libre…", **(options.get('etat_commun') or {}),
            })
            create_job(session, projet.org_id, projet.id, tache, payload={'projet': project_id, 'options': options}, job_id=job_id)
        return job_id
    except Exception:
        logger.exception("Calcul %s non confié au worker (projet=%s) : mené par le site", tache, project_id)
        return None


def lancer_en_arriere_plan(tache: str, project_id: str, message_initial: str, **options) -> str:
    """Marque le projet « en cours », confie le calcul au worker ou à un thread, et retourne son identifiant."""
    if get_config().CALCULS_PAR_WORKER:
        confie = _confier_au_worker(tache, project_id, options)
        if confie:
            return confie
    options['etat_final'] = partial(ETATS_FINAUX[tache], arguments=options['arguments'])
    job_id = f'{tache}-{uuid.uuid4().hex}'
    ecrire_etat(Path('projects') / project_id, {
        'job_id': job_id, 'status': 'running', 'progress': 0, 'message': message_initial,
        **(options.get('etat_commun') or {}),
    })
    logger.info("Calcul %s lancé (projet=%s, job=%s)", tache, project_id, job_id)
    threading.Thread(target=executer_calcul, args=(job_id, tache, project_id), kwargs=options, daemon=True).start()
    return job_id
