"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-24
Objet : Sélection des séries horaires à tracer et seuils réellement appliqués au projet.
        Les figures montrent les éléments les plus défavorables (pression minimale la plus
        basse, vitesse maximale la plus haute) et lisent les seuils du calcul
        (params_used) au lieu de valeurs écrites en dur.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional


def _nombre(valeur: Any) -> Optional[float]:
    try:
        nombre = float(valeur)
    except (TypeError, ValueError):
        return None
    if nombre != nombre:  # NaN
        return None
    return nombre


def _premier_nombre(params: Dict[str, Any], cles: Iterable[str]) -> Optional[float]:
    for cle in cles:
        nombre = _nombre(params.get(cle))
        if nombre is not None:
            return nombre
    return None


PRESSION_NEGATIVE_M = -0.05   # au-dessus, l'affichage donnerait « 0,0 m » (même règle que hp-lecture.js)


def seuils_projet(params_used: Optional[Dict[str, Any]]) -> Dict[str, Optional[float]]:
    """Seuils du calcul en cours, lus dans params_used (ou une configuration équivalente).

    Aucune valeur par défaut : un seuil absent reste None et n'est pas tracé.
    """
    params = dict(params_used or {})
    return {
        "pression_min": _premier_nombre(params, ("seuil", "seuil_min", "pressure_min", "pressureMin")),
        "pression_max": _premier_nombre(params, ("seuil_max", "pressure_max", "pressureMax")),
        "vitesse_min": _premier_nombre(params, ("seuil_vitesse_min", "velocity_min", "velocityMin")),
        "vitesse_max": _premier_nombre(params, ("seuil_vitesse_max", "velocity_max", "velocityMax")),
    }


def selectionner_noeuds_defavorables(
    pression_ts: Optional[Dict[str, List[float]]],
    limite: int = 12,
    exclure: Iterable[str] = (),
    sans_abonne: Iterable[str] = (),
) -> List[str]:
    """Nœuds triés par pression minimale croissante (le plus défavorable d'abord).

    Un point sans abonné (entrée de pompe, nœud de passage…) n'est défavorable que si sa pression est négative.
    """
    exclus, sans = set(exclure or ()), set(sans_abonne or ())
    classement = []
    for node_id, serie in (pression_ts or {}).items():
        if node_id in exclus:
            continue
        valeurs = [v for v in (_nombre(x) for x in (serie or [])) if v is not None]
        if not valeurs:
            continue
        if node_id in sans and min(valeurs) >= PRESSION_NEGATIVE_M:
            continue
        classement.append((min(valeurs), node_id))
    classement.sort(key=lambda item: (item[0], item[1]))
    return [node_id for _, node_id in classement[:limite]]


def selectionner_conduites_defavorables(
    vitesse_ts: Optional[Dict[str, List[float]]],
    limite: int = 12,
) -> List[str]:
    """Conduites triées par vitesse maximale (valeur absolue) décroissante."""
    classement = []
    for link_id, serie in (vitesse_ts or {}).items():
        valeurs = [abs(v) for v in (_nombre(x) for x in (serie or [])) if v is not None]
        if not valeurs:
            continue
        classement.append((-max(valeurs), link_id))
    classement.sort(key=lambda item: (item[0], item[1]))
    return [link_id for _, link_id in classement[:limite]]


# Couleurs distinctes au-delà du cycle matplotlib (10) ; le style de trait varie ensuite.
COULEURS_SERIES = (
    "#1e40af", "#dc2626", "#059669", "#d97706", "#7c3aed", "#0891b2",
    "#be185d", "#65a30d", "#ea580c", "#4b5563", "#9333ea", "#0d9488",
    "#b45309", "#1d4ed8", "#a21caf", "#15803d",
)
STYLES_SERIES = ("-", "--", "-.", ":")


def style_serie(index: int) -> tuple[str, str]:
    """Couleur et style de trait d'une série : 12 courbes restent distinguables."""
    return (
        COULEURS_SERIES[index % len(COULEURS_SERIES)],
        STYLES_SERIES[(index // len(COULEURS_SERIES)) % len(STYLES_SERIES)],
    )
