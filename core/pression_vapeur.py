"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Limite physique des pressions négatives : sous la pression de vapeur, l'eau se vaporise. Elle dépend de
        la pression atmosphérique, donc de l'altitude du réseau (ADR 0020). Sert à qualifier et à afficher un
        résultat d'EPANET, jamais à le modifier.
"""

import logging

import numpy as np

from core.donnees_terrain import nombre, sections_inp
from core.inp_parser import unites_modele

logger = logging.getLogger(__name__)

SEUIL_DEFAUT_M = -10.0         # altitude du réseau inconnue
KPA_PAR_M = 9.80665            # poids d'un mètre d'eau
VAPEUR_20C_KPA = 2.338         # pression de vapeur de l'eau à 20 °C

_courant = SEUIL_DEFAUT_M


def seuil_a_l_altitude(altitude_m: float) -> float:
    """Pression relative (m, au dixième) sous laquelle l'eau à 20 °C se vaporise. Pression atmosphérique : FAO 56, équation 7."""
    atmosphere = 101.3 * ((293 - 0.0065 * altitude_m) / 293) ** 5.26
    return round((VAPEUR_20C_KPA - atmosphere) / KPA_PAR_M, 1)


def seuil_du_modele(inp_path) -> float:
    """Seuil à l'altitude médiane des nœuds du fichier ; les altitudes à 0 m d'un réseau en hauteur ne la faussent pas."""
    try:
        metres = 0.3048 if unites_modele(inp_path)[1] else 1.0
        cotes = [nombre(m[1]) * metres for m in sections_inp(inp_path).get('JUNCTIONS', []) if len(m) > 1]
        altitude = float(np.median([z for z in cotes if z] or [0.0]))
        return seuil_a_l_altitude(altitude) if -500 <= altitude <= 6000 else SEUIL_DEFAUT_M
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("Altitude du réseau illisible, limite de %s m retenue : %s", SEUIL_DEFAUT_M, exc)
        return SEUIL_DEFAUT_M


def adopter(inp_path) -> None:
    """Un processus de calcul ne traite qu'un projet : ses figures emploient toutes le seuil de ce modèle."""
    global _courant
    _courant = seuil_du_modele(inp_path) if inp_path else SEUIL_DEFAUT_M


def seuil_courant() -> float:
    return _courant
