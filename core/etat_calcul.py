"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-25
Objet : Lecture et écriture de projects/<id>/simulation_status.json. L'écriture est atomique : la page
        qui suit un calcul ne lit jamais un état à moitié écrit (elle l'afficherait « interrompu »).
        Un état « running » porte l'identité du processus qui l'écrit, c'est-à-dire celui qui calcule.
"""

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from core.identite_processus import identite_courante

FICHIER_ETAT = 'simulation_status.json'
# Un calcul vivant réécrit son état toutes les RAPPEL_SUIVI_S secondes, même sans avancer. Sans signe de
# vie pendant DELAI_INACTIVITE_S, il est tenu pour coupé (serveur redémarré) : il ne verrouille plus rien.
RAPPEL_SUIVI_S = 20.0
DELAI_INACTIVITE_S = 3 * 60


def remplacer_fichier(temporaire: Path, cible: Path) -> None:
    """Renommage atomique ; sous Windows il peut échouer tant qu'un lecteur garde le fichier ouvert."""
    for tentative in range(10):
        try:
            os.replace(temporaire, cible)
            return
        except PermissionError:
            if tentative == 9:
                temporaire.unlink(missing_ok=True)
                raise
            time.sleep(0.02 * (tentative + 1))


def lire_etat(dossier: str | Path) -> dict[str, Any]:
    """État enregistré, ou dictionnaire vide s'il est absent ou illisible."""
    for tentative in range(10):   # même patience que remplacer_fichier : une machine chargée garde le verrou
        try:
            etat = json.loads((Path(dossier) / FICHIER_ETAT).read_text(encoding='utf-8'))
            return etat if isinstance(etat, dict) else {}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            time.sleep(0.02 * (tentative + 1))  # Windows : fichier en cours de remplacement
    return {}


def ecrire_etat(dossier: str | Path, etat: dict[str, Any]) -> None:
    if str(etat.get('status', '')).lower() == 'running' and not etat.get('en_attente'):
        # Un calcul en attente n'appartient à aucun processus : il survit à l'arrêt du site.
        # Seul le processus qui mène le calcul écrit « running » : un redémarrage se voit aussitôt.
        etat = {**etat, 'proprietaire': identite_courante()}
    cible = Path(dossier) / FICHIER_ETAT
    temporaire = cible.with_name(f'{FICHIER_ETAT}.{os.getpid()}-{threading.get_ident()}.tmp')
    temporaire.write_text(json.dumps(etat, ensure_ascii=False, indent=2), encoding='utf-8')
    remplacer_fichier(temporaire, cible)
