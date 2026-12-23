"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-17
Date de modification : 2026-12-23
Objet : Garde contre le double lancement d'une simulation sur un même projet. Lit l'état écrit
        dans projects/<id>/simulation_status.json ; un état « running » dont le fichier n'a pas
        été mis à jour depuis DELAI_INACTIVITE_S est considéré comme abandonné (serveur arrêté
        en plein calcul) et ne bloque plus. Aucun calcul hydraulique ici.
"""
import json
import time
from pathlib import Path

from core.etat_calcul import DELAI_INACTIVITE_S


MESSAGE_DEJA_EN_COURS = (
    "Une simulation est déjà en cours pour ce projet. "
    "Attendez la fin du calcul ou arrêtez-le avant d'en lancer une autre."
)


def simulation_en_cours(chemin_projet, maintenant=None) -> bool:
    """Vrai si une simulation récente est encore marquée « running » pour ce projet."""
    fichier = Path(chemin_projet) / 'simulation_status.json'
    if not fichier.exists():
        return False
    try:
        with open(fichier, 'r', encoding='utf-8') as flux:
            etat = json.load(flux)
    except (OSError, ValueError):
        return False
    if str(etat.get('status', '')).lower() != 'running':
        return False
    instant = time.time() if maintenant is None else maintenant
    return (instant - fichier.stat().st_mtime) < DELAI_INACTIVITE_S
