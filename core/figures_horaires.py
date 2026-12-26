"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-26
Objet : Figures horaires de publication (pression et vitesse) : enveloppe horaire du réseau,
        élément le plus défavorable et carte des durées hors plage. Aucun calcul hydraulique
        nouveau : les séries et les seuils viennent des résultats déjà produits. L'habillage
        passe par core.plot_layout.habiller_figure (aucune addition à plot_layout.py).
"""

from __future__ import annotations

import math
import textwrap
from pathlib import Path
from statistics import median
from typing import Any, Dict, Iterable, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from core.plot_layout import formater_nombre, habiller_figure, notes_pression_negatives, sauvegarder_figure
from core.series_horaires import selectionner_noeuds_defavorables

COULEUR_MIN = "#dc3c3d"
COULEUR_MEDIANE = "#0fa3b1"
COULEUR_MAX = "#666666"
COULEUR_PLAGE = "#e7f4ea"
COULEUR_RESERVOIR = "#8f97a8"
COULEUR_LIEN = "#cbd5e1"
# Classes de durée : la première vaut 0 h, les suivantes un quart et la moitié de la période.
# Mêmes couleurs que la carte interactive (jetons --hp-ok-mark, --hp-warn-mark, --hp-series-2, --hp-crit-mark).
COULEURS_DUREE = ("#0aac23", "#fbb315", "#f47230", "#dc3c3d")


def _heure(valeur: float) -> str:
    """Heure lisible : « 9 h » pour une heure entière, « 9,5 h » sinon."""
    return f"{valeur:g} h"


def _centile(valeurs_triees, q: float) -> float:
    """Centile par interpolation linéaire entre les valeurs voisines (q de 0 à 1)."""
    if not valeurs_triees:
        return 0.0
    if len(valeurs_triees) == 1:
        return valeurs_triees[0]
    position = q * (len(valeurs_triees) - 1)
    bas = int(math.floor(position))
    haut = min(bas + 1, len(valeurs_triees) - 1)
    return valeurs_triees[bas] + (valeurs_triees[haut] - valeurs_triees[bas]) * (position - bas)


def _series(sim: Optional[Dict[str, Any]], exclure: Iterable[str] = ()):
    sim = sim or {}
    exclus = set(exclure or ()) | set(sim.get("source_node_ids") or [])
    series = {str(k): [float(v) for v in (s or [])] for k, s in (sim.get("node_pressure_ts") or {}).items()
              if str(k) not in exclus}
    heures = [float(h) for h in (sim.get("time_hours") or [])]
    return series, heures


def durees_hors_plage(
    series: Optional[Dict[str, Iterable[float]]],
    heures: Iterable[float],
    seuil_min: Optional[float] = None,
    seuil_max: Optional[float] = None,
) -> Dict[str, Dict[str, Optional[float]]]:
    """Heures passées sous le minimum et au-dessus du maximum, par élément.

    Chaque instant vaut jusqu'au suivant (même règle que l'application, hp-analyse.js).
    Un instant unique (régime permanent) n'a pas de durée : ``sous`` et ``dessus`` valent None,
    jamais 0 (qui laisserait croire à une conformité mesurée).
    """
    heures = [float(h) for h in (heures or [])]
    resultat: Dict[str, Dict[str, Optional[float]]] = {}
    for element_id, serie in (series or {}).items():
        valeurs = [float(v) for v in (serie or [])]
        if not valeurs:
            continue
        if len(valeurs) < 2 or len(heures) < 2:
            resultat[str(element_id)] = {"sous": None, "dessus": None, "min": min(valeurs), "max": max(valeurs)}
            continue
        n = min(len(valeurs), len(heures))
        sous = dessus = 0.0
        for i in range(n - 1):
            pas = heures[i + 1] - heures[i]
            if seuil_min is not None and valeurs[i] < seuil_min:
                sous += pas
            if seuil_max is not None and valeurs[i] > seuil_max:
                dessus += pas
        resultat[str(element_id)] = {"sous": sous, "dessus": dessus, "min": min(valeurs), "max": max(valeurs)}
    return resultat


def geometrie_reseau(inp_path: str | Path) -> Dict[str, Any]:
    """Coordonnées, types de nœuds et tronçons lus dans le .inp (aucun calcul hydraulique)."""
    from core.epanet_interface import charger_reseau
    from core.network_inventory import as_list

    wn = charger_reseau(str(inp_path))
    try:
        noeuds = as_list(wn.getNodeNameID())
        jonctions = set(as_list(wn.getNodeJunctionNameID()))
        reservoirs = set(as_list(wn.getNodeReservoirNameID()))
        baches = set(as_list(wn.getNodeTankNameID()))
        brutes = wn.getNodeCoordinates()
        x_idx, y_idx = brutes.get("x", {}), brutes.get("y", {})
        coords = {}
        for nid in noeuds:
            idx = int(wn.getNodeIndex(nid))
            coords[nid] = (float(x_idx[idx]), float(y_idx[idx]))
        types = {}
        for nid in noeuds:
            types[nid] = (
                "junction" if nid in jonctions
                else "reservoir" if nid in reservoirs
                else "tank" if nid in baches
                else "node"
            )
        liens = []
        nodes_idx = wn.getLinkNodesIndex()
        longueurs = wn.getLinkLength()
        diametres = wn.getLinkDiameter()
        conduites = set(as_list(wn.getLinkPipeNameID()))
        pompes = set(as_list(wn.getLinkPumpNameID()))
        vannes = set(as_list(wn.getLinkValveNameID()))
        types_liens, diametres_liens, longueurs_liens = {}, {}, {}
        for i, lid in enumerate(as_list(wn.getLinkNameID())):
            a, b = nodes_idx[i]
            try:
                longueur = float(longueurs[i])
            except (TypeError, ValueError, IndexError):
                longueur = 0.0
            try:
                diametre = float(diametres[i])
            except (TypeError, ValueError, IndexError):
                diametre = 0.0
            types_liens[str(lid)] = (
                "pipe" if lid in conduites
                else "pump" if lid in pompes
                else "valve" if lid in vannes
                else "link"
            )
            diametres_liens[str(lid)] = diametre
            longueurs_liens[str(lid)] = longueur
            liens.append({
                "id": str(lid),
                "from": noeuds[int(a) - 1],
                "to": noeuds[int(b) - 1],
                "length_m": longueur,
            })
    finally:
        wn.unload()
    return {
        "node_coords": coords,
        "node_types": types,
        "segments": liens,
        "link_types": types_liens,
        "link_diameters": diametres_liens,
        "link_lengths": longueurs_liens,
    }


def _valeur_courte(valeur: float) -> str:
    return formater_nombre(float(valeur), 0 if float(valeur).is_integer() else 1)


def _seuil(ax, valeur, libelle: str, unite: str, couleur: str) -> None:
    if valeur is None:
        return
    ax.axhline(float(valeur), color=couleur, ls="--", lw=1.0,
               label=f"{libelle} ({_valeur_courte(valeur)} {unite})")


def _seuils_courbe(ax, vmin: float, vmax: float, pmin: Optional[float], pmax: Optional[float],
                   unite: str = "m") -> list:
    """Trace seulement les seuils franchis par la série ; renvoie les seuils hors cadre.

    L'axe reste à l'échelle de la série : un seuil non franchi est écrit en texte, il n'étire
    jamais l'ordonnée (même règle que la courbe interactive, hp-analyse.js).
    """
    if pmin is not None and vmin < pmin:
        _seuil(ax, pmin, "Seuil minimal", unite, COULEUR_MIN)
    if pmax is not None and vmax > pmax:
        _seuil(ax, pmax, "Seuil maximal", unite, "#0aac23")
    hors = []
    if pmin is not None and vmin >= pmin:
        hors.append(f"seuil min {_valeur_courte(pmin)} {unite}")
    if pmax is not None and vmax <= pmax:
        hors.append(f"seuil max {_valeur_courte(pmax)} {unite}")
    if hors:
        ax.text(0.01, 0.03, " · ".join(hors) + ", hors cadre", transform=ax.transAxes,
                ha="left", va="bottom", fontsize=7.5, color="#666666")
    return hors


def _legende_exterieure(ax) -> None:
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8, frameon=False)


def _axe_temps(ax, heures) -> None:
    """Axe de 0 à la fin de la simulation, gradué toutes les 3 h (ou 6 h au-delà de 36 h)."""
    fin = max(heures) if heures else 24.0
    if fin <= 0:
        ax.set_xlim(0, 1)
        return
    pas = 3 if fin <= 36 else 6
    ticks = list(range(0, int(fin) + 1, pas))
    if fin - ticks[-1] > 1e-9:
        ticks.append(fin)
    ax.set_xlim(0, fin)
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{v:g} h" for v in ticks])


def enveloppe_horaire(series, heures, seuil_min=None, seuil_max=None) -> Dict[str, Any]:
    """Minimum, médiane, maximum et nombre hors plage à chaque instant, et l'instant le plus chargé.

    Aucune valeur inventée : seules les séries de même longueur que ``heures`` sont retenues.
    """
    heures = [float(h) for h in (heures or [])]
    series = {k: [float(v) for v in s] for k, s in (series or {}).items() if s and len(s) >= len(heures)}
    if not series or not heures:
        raise ValueError("Aucune série horaire complète.")
    points = []
    for i, h in enumerate(heures):
        valeurs = sorted(s[i] for s in series.values())
        points.append({
            "h": h,
            "min": valeurs[0],
            "p10": _centile(valeurs, 0.10),
            "med": median(valeurs),
            "p90": _centile(valeurs, 0.90),
            "max": valeurs[-1],
            "hors": sum(1 for x in valeurs if (seuil_min is not None and x < seuil_min)
                        or (seuil_max is not None and x > seuil_max)),
            "total": len(valeurs),
        })
    crit = max(points, key=lambda p: (p["hors"], -p["min"]))
    return {
        "points": points,
        "heure_critique": crit["h"],
        "hors_critique": crit["hors"],
        "minimum_critique": crit["min"],
        "mediane_critique": crit["med"],
        "total": crit["total"],
    }


def figure_enveloppe(sim, seuils, chemin, titre: str = "Pressions horaires du réseau",
                     exclure: Iterable[str] = ()) -> str:
    """Enveloppe horaire (minimum, médiane, maximum) des pressions des nœuds desservis."""
    sans = sim.get("sans_abonne_ids") or []
    noms = "nœuds desservis" if sans else "jonctions"
    series, heures = _series(sim, [*exclure, *sans])
    series = {k: v for k, v in series.items() if v and len(v) >= len(heures)}
    if not series or not heures:
        raise ValueError("Aucune série horaire de pression à tracer.")
    pmin, pmax = (seuils or {}).get("pression_min"), (seuils or {}).get("pression_max")

    fig, ax = plt.subplots(figsize=(11, 4.6))
    if len(heures) == 1:
        valeurs = sorted(v[0] for v in series.values())
        for y, libelle, couleur in ((valeurs[0], "minimum", COULEUR_MIN),
                                   (median(valeurs), "médiane", COULEUR_MEDIANE),
                                   (valeurs[-1], "maximum", COULEUR_MAX)):
            ax.axhline(y, color=couleur, lw=2.4 if libelle == "médiane" else 1.4,
                       label=f"{libelle} ({formater_nombre(y)} m)")
        ax.set_xlim(0, 1)
        ax.set_xticks([])
        ax.text(0.01, 0.03, "Régime permanent : un seul instant simulé", transform=ax.transAxes, fontsize=9)
        _seuils_courbe(ax, valeurs[0], valeurs[-1], pmin, pmax)
    else:
        env = enveloppe_horaire(series, heures, pmin, pmax)
        points = env["points"]
        mins = [p["min"] for p in points]
        p10s = [p["p10"] for p in points]
        meds = [p["med"] for p in points]
        p90s = [p["p90"] for p in points]
        maxs = [p["max"] for p in points]

        ax.fill_between(heures, mins, maxs, color=COULEUR_MEDIANE, alpha=0.10, lw=0, label="étendue min-max")
        ax.fill_between(heures, p10s, p90s, color=COULEUR_MEDIANE, alpha=0.28, lw=0, label="10e au 90e centile")
        ax.plot(heures, maxs, color=COULEUR_MAX, lw=1.2, label="maximum")
        ax.plot(heures, meds, color=COULEUR_MEDIANE, lw=2.4, label="médiane")
        ax.plot(heures, mins, color=COULEUR_MIN, lw=2.0, label="minimum")
        ax.axvline(env["heure_critique"], color="#333333", lw=0.8, ls=":")
        i_crit = [p["h"] for p in points].index(env["heure_critique"])
        ax.annotate(
            f"{_heure(env['heure_critique'])} : {env['hors_critique']} {noms} hors plage",
            (env["heure_critique"], maxs[i_crit]), textcoords="offset points", xytext=(6, 6), fontsize=8,
        )
        _seuils_courbe(ax, min(mins), max(maxs), pmin, pmax)
    if len(heures) >= 2:
        _axe_temps(ax, heures)
    ax.set_xlabel("Temps simulé (h)")
    ax.set_ylabel("Pression (m)")
    ax.grid(True, ls="--", alpha=0.3)
    _legende_exterieure(ax)
    habiller_figure(fig, titre, note_pied=f"{len(series)} {noms} · {len(heures)} instants")
    chemin = sauvegarder_figure(fig, chemin, dpi=300)
    plt.close(fig)
    return str(chemin)


def figure_noeud_defavorable(sim, seuils, chemin, element: Optional[str] = None,
                             titre: str = "Pression horaire du nœud le plus défavorable",
                             exclure: Iterable[str] = ()) -> str:
    """Courbe horaire d'un seul nœud, surface hors plage et durée mesurée."""
    series, heures = _series(sim, exclure)
    if not series:
        raise ValueError("Aucune série horaire de pression à tracer.")
    sans = set(sim.get("sans_abonne_ids") or [])
    element = element or (selectionner_noeuds_defavorables(series, sans_abonne=sans) or [None])[0]
    if element not in series:
        raise ValueError(f"Nœud absent des séries : {element}")
    serie = series[element]
    # Sans abonné, la plage du projet ne s'applique pas : le repère est une pression positive.
    pmin, pmax = (0.0, None) if element in sans else ((seuils or {}).get("pression_min"), (seuils or {}).get("pression_max"))
    durees = durees_hors_plage({element: serie}, heures, pmin, pmax)[element]

    fig, ax = plt.subplots(figsize=(9, 4.2))
    if len(heures) >= 2:
        n = min(len(serie), len(heures))
        temps, valeurs = heures[:n], serie[:n]
        ax.plot(temps, valeurs, color=COULEUR_MEDIANE, lw=1.8,
                marker="o" if n <= 48 else None, ms=3, label=element)
        if pmin is not None and any(v < pmin for v in valeurs):
            ax.fill_between(temps, valeurs, pmin, where=[v < pmin for v in valeurs],
                            color=COULEUR_MIN, alpha=0.25, interpolate=True, label="sous le seuil minimal")
        if pmax is not None and any(v > pmax for v in valeurs):
            ax.fill_between(temps, valeurs, pmax, where=[v > pmax for v in valeurs],
                            color="#f2a600", alpha=0.25, interpolate=True, label="au-dessus du seuil maximal")
        i_min, i_max = valeurs.index(min(valeurs)), valeurs.index(max(valeurs))
        ax.annotate(f"min {formater_nombre(valeurs[i_min])} m à {_heure(temps[i_min])}",
                    (temps[i_min], valeurs[i_min]), textcoords="offset points", xytext=(8, 12), fontsize=8)
        ax.annotate(f"max {formater_nombre(valeurs[i_max])} m à {_heure(temps[i_max])}",
                    (temps[i_max], valeurs[i_max]), textcoords="offset points", xytext=(8, 8), fontsize=8)
        if durees["sous"] is not None:
            ax.text(0.99, 0.02,
                    f"{_heure(durees['sous'])} sous le seuil · {_heure(durees['dessus'])} au-dessus",
                    transform=ax.transAxes, ha="right", fontsize=8)
    else:
        valeur = serie[0]
        ax.axhline(valeur, color=COULEUR_MEDIANE, lw=2.0, label=element)
        ax.scatter([0.5], [valeur], color=COULEUR_MEDIANE, zorder=3)
        ax.set_xlim(0, 1)
        ax.set_xticks([])
        ax.annotate(f"{formater_nombre(valeur)} m", (0.5, valeur), textcoords="offset points", xytext=(8, 8), fontsize=8)
        ax.text(0.01, 0.03, "Régime permanent : un seul instant simulé", transform=ax.transAxes, fontsize=9)

    _seuils_courbe(ax, min(serie), max(serie), pmin, pmax)
    if len(heures) >= 2:
        _axe_temps(ax, heures)
    notes = notes_pression_negatives(serie)
    if notes:
        ax.text(0.01, 0.97, textwrap.fill(" ".join(notes), 58), transform=ax.transAxes, va="top", fontsize=7.5,
                color="#7f1d1d",
                bbox={"facecolor": "white", "edgecolor": "#e5b4b4", "alpha": 0.92, "boxstyle": "round,pad=0.3"})
    ax.set_xlabel("Temps simulé (h)")
    ax.set_ylabel("Pression (m)")
    ax.grid(True, ls="--", alpha=0.3)
    _legende_exterieure(ax)
    habiller_figure(fig, f"{titre} : {element}", note_pied=f"{element}{' (sans abonné)' if element in sans else ''} · {len(heures)} instants")
    chemin = sauvegarder_figure(fig, chemin, dpi=300)
    plt.close(fig)
    return str(chemin)


def _classes_duree(total: float):
    return (
        (COULEURS_DUREE[0], "0 h"),
        (COULEURS_DUREE[1], f"jusqu'à {_valeur_courte(total * 0.25)} h"),
        (COULEURS_DUREE[2], f"{_valeur_courte(total * 0.25)} à {_valeur_courte(total * 0.5)} h"),
        (COULEURS_DUREE[3], f"plus de {_valeur_courte(total * 0.5)} h"),
    )


def _classe_duree(heures: float, total: float):
    classes = _classes_duree(total)
    if heures <= 0:
        return classes[0]
    if heures <= total * 0.25:
        return classes[1]
    if heures <= total * 0.5:
        return classes[2]
    return classes[3]


def figure_carte_durees(durees, geometrie, seuils, chemin,
                        titre: str = "Heures sous la pression minimale par nœud",
                        total: Optional[float] = None) -> str:
    """Carte des nœuds colorés par les heures passées sous le seuil de pression.

    Anneau rouge autour des nœuds qui dépassent aussi le seuil maximal. Les réservoirs et
    bâches restent des carrés neutres (aucune durée de service à lire).
    """
    from core.carte_habillage import habiller_carte

    coords = (geometrie or {}).get("node_coords") or {}
    types = (geometrie or {}).get("node_types") or {}
    segments = (geometrie or {}).get("segments") or []
    if not coords or not durees:
        raise ValueError("Coordonnées ou durées indisponibles pour la carte.")

    total = float(total) if total else max([1.0] + [float((d or {}).get("sous") or 0) for d in durees.values()])
    pmin, pmax = (seuils or {}).get("pression_min"), (seuils or {}).get("pression_max")

    fig, ax = plt.subplots(figsize=(11, 7))
    for seg in segments:
        a, b = coords.get(seg["from"]), coords.get(seg["to"])
        if a and b:
            ax.plot([a[0], b[0]], [a[1], b[1]], color=COULEUR_LIEN, lw=0.7, zorder=1)

    for nid, (x, y) in coords.items():
        if types.get(nid) != "junction":
            continue
        d = durees.get(nid)
        if not d:
            continue
        couleur, _ = _classe_duree(float(d.get("sous") or 0.0), total)
        ax.scatter([x], [y], s=22, c=couleur, edgecolors="white", linewidths=0.6, zorder=3)
        if float(d.get("dessus") or 0.0) > 0:
            ax.scatter([x], [y], s=70, facecolors="none", edgecolors=COULEUR_MIN, linewidths=1.6, zorder=4)

    rx = [coords[n][0] for n in coords if types.get(n) in ("reservoir", "tank")]
    ry = [coords[n][1] for n in coords if types.get(n) in ("reservoir", "tank")]
    if rx:
        ax.scatter(rx, ry, marker="s", s=42, c=COULEUR_RESERVOIR, edgecolors="#1e2430", linewidths=0.8, zorder=4)

    handles = []
    for couleur, libelle in _classes_duree(total):
        handles.append(Line2D([], [], marker="o", ls="", markerfacecolor=couleur,
                              markeredgecolor="white", markersize=7, label=libelle))
    if any(float((d or {}).get("dessus") or 0) > 0 for d in durees.values()):
        handles.append(Line2D([], [], marker="o", ls="", markerfacecolor="none",
                              markeredgecolor=COULEUR_MIN, markeredgewidth=2, markersize=8,
                              label="au-dessus du seuil max"))
    if any(t in ("reservoir", "tank") for t in types.values()):
        handles.append(Line2D([], [], marker="s", ls="", markerfacecolor=COULEUR_RESERVOIR,
                              markeredgecolor="#1e2430", markersize=7, label="réservoir, bâche"))

    reseau = {
        "node_coords": coords,
        "segments": [{"link_id": s["id"], "from": s["from"], "to": s["to"], "length_m": s.get("length_m", 0.0)}
                     for s in segments],
    }
    ax.set_aspect("equal", adjustable="box")
    habiller_carte(ax, reseau=reseau, legende=None)
    fig.legend(handles=handles, loc="center left", bbox_to_anchor=(0.9, 0.5), fontsize=8, frameon=False)
    seuil_texte = f"seuil min {_valeur_courte(pmin)} m" if pmin is not None else "seuil min non défini"
    if pmax is not None:
        seuil_texte += f" · seuil max {_valeur_courte(pmax)} m"
    ax.text(0.01, 0.99,
            f"{len([n for n in coords if types.get(n) == 'junction'])} jonctions · "
            f"{_valeur_courte(total)} h simulées · {seuil_texte}",
            transform=ax.transAxes, va="top", fontsize=8, color="#666666")
    habiller_figure(fig, titre)
    chemin = sauvegarder_figure(fig, chemin, dpi=300)
    plt.close(fig)
    return str(chemin)
