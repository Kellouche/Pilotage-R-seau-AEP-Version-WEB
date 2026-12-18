"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Ligne piézométrique d'un chemin critique en figure de publication : charge et cote du
        terrain le long du chemin (distance cumulée), charge minimale admissible (terrain +
        seuil), charge du réservoir d'origine en ligne statique, pertes de charge et déficit dû au
        relief au point le plus défavorable, pression et niveaux négatifs de la 6c-bis.
        Aucun calcul hydraulique nouveau : charge par différence des pertes déjà calculées,
        cotes lues dans le .inp. L'habillage passe par core.plot_layout.habiller_figure.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

from core.plot_layout import formater_nombre, habiller_figure, notes_pression_negatives, sauvegarder_figure

COULEUR_CHARGE = "#0fa3b1"
COULEUR_TERRAIN = "#9ca3af"
COULEUR_SEUIL = "#dc3c3d"
COULEUR_STATIQUE = "#111827"


def vc(valeur) -> str:
    """Valeur courte en français : « 0,5 », « 25 », « 185 »."""
    return formater_nombre(float(valeur), 0 if float(valeur).is_integer() else 1)


def cotes_et_sources(inp_path: str | Path):
    """Cote des nœuds, réservoirs et bâches lus dans le .inp (la cote d'une bâche n'est pas son niveau)."""
    from core.epanet_interface import charger_reseau
    from core.network_inventory import as_list

    wn = charger_reseau(str(inp_path))
    try:
        ids = as_list(wn.getNodeNameID())
        cotes = dict(zip(ids, [float(v) for v in wn.getNodeElevations()]))
        reservoirs = set(as_list(wn.getNodeReservoirNameID()))
        baches = set(as_list(wn.getNodeTankNameID()))
    finally:
        wn.unload()
    return cotes, reservoirs, baches


def points_du_chemin(chemin: Dict[str, Any], cotes: Dict[str, float], charge_source: float,
                     seuil_min: float) -> Dict[str, Any]:
    """Charge décroissante par les pertes de charge, terrain lu au nœud, seuil traduit en charge."""
    charge, distance = float(charge_source), 0.0
    points = [{"x": 0.0, "noeud": chemin.get("source"), "charge": charge, "terrain": None}]
    for segment in chemin.get("segments") or []:
        distance += float(segment.get("length_m") or 0.0)
        charge -= float(segment.get("head_loss_m") or 0.0)
        terrain = cotes.get(str(segment.get("node_to")))
        points.append({"x": distance, "noeud": segment.get("node_to"), "charge": charge,
                       "terrain": terrain, "conduite": segment.get("pipe_id")})
    for point in points:
        if point["terrain"] is None:
            point["seuil"] = point["pression"] = None
        else:
            point["seuil"] = point["terrain"] + float(seuil_min)
            point["pression"] = point["charge"] - point["terrain"]
    valides = [p for p in points if p["pression"] is not None]
    pire = min(valides, key=lambda p: p["pression"]) if valides else None
    if pire is not None:
        pire["pertes"] = float(charge_source) - pire["charge"]
        pire["deficit"] = max(0.0, pire["seuil"] - float(charge_source))
    return {
        "source": chemin.get("source"),
        "cible": chemin.get("target"),
        "charge_source": float(charge_source),
        "longueur": distance,
        "points": points,
        "pire": pire,
        "pire_index": points.index(pire) if pire is not None else None,
        "notes": notes_pression_negatives([p["pression"] for p in valides]),
        "perte_totale": sum(float(s.get("head_loss_m") or 0.0) for s in chemin.get("segments") or []),
    }


def choisir_chemin(chemins: Dict[str, Any], cotes: Dict[str, float], seuil_min: float) -> Optional[Dict[str, Any]]:
    """Chemin le plus défavorable : plus basse pression à l'extrémité, sinon plus grande perte."""
    candidats = []
    for chemin in (chemins or {}).values():
        charge = cotes.get(str(chemin.get("source")))
        if charge is None:
            continue
        profil = points_du_chemin(chemin, cotes, charge, seuil_min)
        if profil["pire"] is not None:
            candidats.append((profil["pire"]["pression"], -profil["perte_totale"], chemin))
    if not candidats:
        return None
    candidats.sort(key=lambda x: (x[0], x[1]))
    return candidats[0][2]


def figure_piezometrie(chemin, cotes, reservoirs, baches, seuils, chemin_png,
                       titre: Optional[str] = None, note_unites: str = "") -> str:
    source = chemin.get("source")
    if source in baches:
        raise ValueError("Niveau de la bâche à l'instant tracé non disponible dans les résultats.")
    charge_source = cotes.get(str(source))
    if charge_source is None:
        raise ValueError(f"Charge du réservoir d'origine indisponible : {source}")
    profil = points_du_chemin(chemin, cotes, charge_source, seuils.get("pression_min") or 0.0)
    points = profil["points"]
    km = profil["longueur"] >= 1000
    div = 1000.0 if km else 1.0
    xs = [p["x"] / div for p in points]
    charges = [p["charge"] for p in points]
    terrains = [p["terrain"] if p["terrain"] is not None else float("nan") for p in points]
    seuils_charge = [p["seuil"] if p["seuil"] is not None else float("nan") for p in points]
    pmin, pmax = seuils.get("pression_min"), seuils.get("pression_max")
    pire = profil["pire"]

    fig, ax = plt.subplots(figsize=(11, 5.2))
    valides = [v for v in terrains + charges if v == v]
    ax.fill_between(xs, min(valides) - 2, terrains, color=COULEUR_TERRAIN, alpha=0.28, lw=0, label="Cote du terrain")
    ax.plot(xs, terrains, color=COULEUR_TERRAIN, lw=1.4)
    ax.plot(xs, seuils_charge, color=COULEUR_SEUIL, lw=1.2, ls="--",
            label=f"Charge minimale admissible (terrain + {vc(pmin)} m)")
    ax.axhline(charge_source, color=COULEUR_STATIQUE, lw=1.4, ls=":",
               label=f"Charge du réservoir (niveau d'eau) : {vc(charge_source)} m")
    ax.plot(xs, charges, color=COULEUR_CHARGE, lw=2.0, marker="o", ms=3.2, label="Charge (ligne piézométrique)")

    for i, point in enumerate(points):
        if point["pression"] is None:
            continue
        if point["pression"] < -10:
            ax.scatter([xs[i]], [charges[i]], color=COULEUR_SEUIL, s=34, zorder=5, label="Demande non satisfaite" if i == 0 else None)
        elif point["pression"] < 0:
            ax.scatter([xs[i]], [charges[i]], color="#fbb315", s=34, zorder=5, label="Dépression" if i == 0 else None)

    if pire:
        x = pire["x"] / div
        a_droite = x < max(xs) * 0.6
        decalage, ancre = (10, "left") if a_droite else (-10, "right")
        cadre = {"facecolor": "white", "edgecolor": "none", "alpha": 0.85, "pad": 1.5}
        ax.annotate("", xy=(x, pire["charge"]), xytext=(x, pire["terrain"]),
                    arrowprops={"arrowstyle": "<->", "color": COULEUR_CHARGE, "lw": 1.4})
        ax.annotate(f"pression {vc(pire['pression'])} m", (x, (pire["charge"] + pire["terrain"]) / 2),
                    textcoords="offset points", xytext=(decalage, 0), fontsize=8, color=COULEUR_CHARGE,
                    va="center", ha=ancre, bbox=cadre)
        ax.annotate("", xy=(x, charge_source), xytext=(x, pire["charge"]),
                    arrowprops={"arrowstyle": "<->", "color": COULEUR_STATIQUE, "lw": 1.2})
        ax.annotate(f"pertes de charge {vc(pire['pertes'])} m", (x, (charge_source + pire["charge"]) / 2),
                    textcoords="offset points", xytext=(decalage, 0), fontsize=8,
                    va="center", ha=ancre, bbox=cadre)
        if pire["deficit"] > 0:
            ax.annotate("", xy=(x, pire["seuil"]), xytext=(x, charge_source),
                        arrowprops={"arrowstyle": "<->", "color": COULEUR_SEUIL, "lw": 1.2})
            ax.annotate(f"déficit dû au relief {vc(pire['deficit'])} m", (x, (pire["seuil"] + charge_source) / 2),
                        textcoords="offset points", xytext=(decalage, 0), fontsize=8, color=COULEUR_SEUIL,
                        va="center", ha=ancre, bbox=cadre)
        ax.axvline(x, color="#333333", lw=0.7, ls=":")

    ax.annotate(f"charge du réservoir {source} : {vc(charge_source)} m", (0, charge_source),
                textcoords="offset points", xytext=(8, 6), fontsize=8)
    if profil["notes"]:
        ax.text(0.99, 0.03, "\n".join(profil["notes"]), transform=ax.transAxes, fontsize=7, ha="right", va="bottom",
                bbox={"facecolor": "white", "edgecolor": "#e5b4b4", "alpha": 0.9, "boxstyle": "round,pad=0.3"})

    if note_unites:
        ax.text(0.01, 0.99, note_unites, transform=ax.transAxes, va="top", fontsize=8, color="#b91c1c")
    ax.set_xlabel("Distance cumulée depuis la source (" + ("km" if km else "m") + ")")
    ax.set_ylabel("Charge et cote (m)")
    ax.grid(True, ls="--", alpha=0.3)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, pos: f"{x:g}".replace(".", ",")))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, pos: f"{x:g}".replace(".", ",")))
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8, frameon=False)
    habiller_figure(
        fig,
        titre or f"Ligne piézométrique du chemin critique vers {profil['cible']}",
        note_pied=f"source {source} · {len(points) - 1} tronçons · seuils {vc(pmin)}-{vc(pmax)} m"
                  f" · perte totale {vc(profil['perte_totale'])} m · Source : calcul analysé",
    )
    sauvegarder_figure(fig, chemin_png, dpi=300)
    plt.close(fig)
    return str(chemin_png)
