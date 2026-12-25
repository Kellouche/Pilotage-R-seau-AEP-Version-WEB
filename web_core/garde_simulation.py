"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-17
Date de modification : 2026-12-25
Objet : Garde contre le double lancement d'une simulation sur un même projet. Lit l'état écrit
        dans projects/<id>/simulation_status.json ; un état « running » dont le fichier n'a pas
        été mis à jour depuis DELAI_INACTIVITE_S est considéré comme abandonné (serveur arrêté
        en plein calcul) et ne bloque plus ; il l'est aussitôt si le processus qui le menait, sur cette
        machine, n'existe plus. Aucun calcul hydraulique ici.
"""
import time
from pathlib import Path

from core.etat_calcul import DELAI_INACTIVITE_S, FICHIER_ETAT, lire_etat
from core.identite_processus import processus_disparu

MESSAGE_DEJA_EN_COURS = (
    "Une simulation est déjà en cours pour ce projet. "
    "Attendez la fin du calcul ou arrêtez-le avant d'en lancer une autre."
)


def _confie_au_worker(job_id) -> bool:
    """Calcul en attente d'un worker, ou que celui-ci vient de prendre : seule la base le sait, l'attente peut être longue."""
    from core.jobs import get_job_info
    travail = get_job_info(str(job_id)) if job_id else None
    return bool(travail and travail['status'] in ('pending', 'running'))


def simulation_en_cours(chemin_projet, maintenant=None) -> bool:
    """Vrai si une simulation récente est encore marquée « running » pour ce projet."""
    etat = lire_etat(chemin_projet)   # réessaie quand le fichier est en cours de remplacement
    if str(etat.get('status', '')).lower() != 'running':
        return False
    if etat.get('en_attente'):
        return _confie_au_worker(etat.get('job_id'))
    if processus_disparu(etat.get('proprietaire')):
        return False
    instant = time.time() if maintenant is None else maintenant
    return (instant - (Path(chemin_projet) / FICHIER_ETAT).stat().st_mtime) < DELAI_INACTIVITE_S
