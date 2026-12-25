"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-25
Objet : Ligne piézométrique du trajet le plus défavorable en figure de publication : terrain, plage de service et
        charges calculées par EPANET à chaque nœud (une pompe fait monter la ligne, une vanne la fait descendre),
        pression à l'arrivée. Trajet : core/trajet_eau.py. L'habillage passe par core.plot_layout.habiller_figure.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

from core.plot_layout import formater_nombre, habiller_figure, notes_pression_negatives, sauvegarder_figure

COULEUR_CHARGE = "#1f6fd0"
COULEUR_DEFAUT = "#dc3c3d"
COULEUR_TERRAIN = "#7c8b9d"
COULEUR_PLAGE = "#16a34a"
SAUT_VISIBLE_M = 0.5


def vc(valeur) -> str:
    """Valeur courte en français : « 0,5 », « 25 », « 185 »."""
    return formater_nombre(float(valeur), 0 if float(valeur).is_integer() else 1)


def heure(h: float) -> str:
    minutes = round(h * 60)
    return f"{minutes // 60} h" + (f" {minutes % 60:02d}" if minutes % 60 else "")


def trajet_a_publier(inp_path: str | Path, sim: dict[str, Any], sans_abonne, ouvrages: dict | None = None,
                     altitudes_douteuses=()) -> tuple[dict[str, Any] | None, set[str]]:
    """Trajet vers l'abonné le plus défavorable du calcul, et les nœuds où la plage de service ne s'applique pas."""
    from core.inp_parser import parse_inp_file
    from core.trajet_eau import Trajets

    noeuds, liens, _ = parse_inp_file(str(inp_path))
    pompes = {p["id"]: p.get("plages") or [] for p in (ouvrages or {}).get("pompes") or []}
    exclus = set(sans_abonne) | set(altitudes_douteuses)
    return Trajets(noeuds, liens, sim, pompes).plus_defavorable(exclus), exclus


def figure_piezometrie(trajet: dict[str, Any], seuils: dict[str, Any], chemin_png, exclus=frozenset(), note_unites: str = "") -> str:
    points, fin = trajet["points"], trajet["points"][-1]
    km = trajet["longueur"] >= 1000
    div = 1000.0 if km else 1.0
    xs = [p["x"] / div for p in points]
    charges = [p["charge"] for p in points]
    # Terrain et plage : à partir de la première jonction, le modèle ne donne pas l'altitude du sol sous la source.
    sols = [p for p in points if p["terrain"] is not None]
    xs_sol, terrains = [p["x"] / div for p in sols], [p["terrain"] for p in sols]
    pmin, pmax = seuils.get("pression_min"), seuils.get("pression_max")

    def en_defaut(p) -> bool:
        if p["type"] != "junction":
            return False
        return p["pression"] < (-0.05 if p["noeud"] in exclus or pmin is None else pmin)

    fig, ax = plt.subplots(figsize=(11, 5.2))
    bas = min(terrains + charges)
    haut = max(charges + [t + (pmin or 0) for t in terrains])
    marge = (haut - bas) * 0.08 or 1.0
    if pmin is not None and pmax is not None:
        ax.fill_between(xs_sol, [t + pmin for t in terrains], [t + pmax for t in terrains], color=COULEUR_PLAGE, alpha=0.10, lw=0,
                        label=f"Plage de service ({vc(pmin)} à {vc(pmax)} m au-dessus du terrain)")
    ax.fill_between(xs_sol, bas - marge, terrains, color=COULEUR_TERRAIN, alpha=0.30, lw=0, label="Terrain")
    ax.plot(xs_sol, terrains, color=COULEUR_TERRAIN, lw=1.4)
    legendes = set()
    for i in range(1, len(points)):
        saut = points[i]["type_lien"] != "pipe"
        defaut = not saut and en_defaut(points[i])
        nom = None if saut else "Pression insuffisante" if defaut else "Ligne piézométrique (charge)"
        ax.plot(xs[i - 1:i + 1], charges[i - 1:i + 1], color=COULEUR_DEFAUT if defaut else COULEUR_CHARGE,
                lw=1.6 if saut else 2.2, ls=":" if saut else "-", label=None if nom in legendes else nom)
        legendes.add(nom)
        ecart = charges[i] - charges[i - 1]
        if not saut or abs(ecart) < SAUT_VISIBLE_M:
            continue
        ax.plot([xs[i]], [(charges[i] + charges[i - 1]) / 2], color=COULEUR_CHARGE, ms=7, marker="^" if ecart > 0 else "v")
        ax.annotate(f"{points[i]['lien'].removeprefix('~@')} {'+' if ecart > 0 else '−'}{vc(round(abs(ecart)))} m",
                    (xs[i], max(charges[i], charges[i - 1])), textcoords="offset points", xytext=(0, 7), fontsize=8,
                    ha="left" if xs[i] < max(xs) * 0.08 else "center")
    ax.plot([xs[-1]], [charges[-1]], marker="o", ms=5, color=COULEUR_DEFAUT if en_defaut(fin) else COULEUR_CHARGE)

    # Pression à l'arrivée : l'écart entre la ligne et le terrain.
    ax.annotate("", xy=(xs[-1], fin["charge"]), xytext=(xs[-1], fin["terrain"]),
                arrowprops={"arrowstyle": "<->", "color": "#111827", "lw": 1.3})
    etroit = abs(fin["pression"]) < (haut - bas) * 0.12   # pas la place entre la ligne et le terrain : au-dessus
    ax.annotate(f"pression au sol {vc(fin['pression'])} m", (xs[-1], max(fin["charge"], fin["terrain"]) if etroit else (fin["charge"] + fin["terrain"]) / 2),
                textcoords="offset points", xytext=(0, 14) if etroit else (-10, 0), fontsize=9, va="center", ha="right", bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.85, "pad": 1.5})
    depart = "réservoir" if points[0]["type"] == "tank" else "bâche"
    ax.annotate(f"{depart} {trajet['source']} : {vc(points[0]['charge'])} m", (0, charges[0]), textcoords="offset points",
                xytext=(2, 9), fontsize=8)
    notes = notes_pression_negatives([p["pression"] for p in points if p["type"] == "junction"])
    if notes:
        ax.text(0.99, 0.03, "\n".join(notes), transform=ax.transAxes, fontsize=7, ha="right", va="bottom",
                bbox={"facecolor": "white", "edgecolor": "#e5b4b4", "alpha": 0.9, "boxstyle": "round,pad=0.3"})
    if note_unites:
        ax.text(0.01, 0.99, note_unites, transform=ax.transAxes, va="top", fontsize=8, color="#b91c1c")

    ax.set_ylim(bas - marge, haut + marge * 1.6)
    ax.set_xlabel("Distance parcourue par l'eau (" + ("km" if km else "m") + ")")
    ax.set_ylabel("Hauteur (m)")
    ax.grid(True, ls="--", alpha=0.3)
    for axe in (ax.xaxis, ax.yaxis):
        axe.set_major_formatter(FuncFormatter(lambda x, pos: f"{x:g}".replace(".", ",")))
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8, frameon=False)
    habiller_figure(
        fig,
        f"Ligne piézométrique de {trajet['source']} à {trajet['cible']}, à {heure(trajet['heure'])}",
        note_pied=f"trajet le plus rapide de l'eau · {len(points) - 1} tronçons · charges calculées par EPANET",
    )
    sauvegarder_figure(fig, chemin_png, dpi=300)
    plt.close(fig)
    return str(chemin_png)
