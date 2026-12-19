"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Figures de vitesses (publication) et bilan des conduites : classes de vitesse de pointe
        (débit nul, moins de 0,1, 0,1 à 0,3, 0,3 au seuil d'autocurage, seuil d'autocurage au
        seuil haut, plus de seuil haut), enveloppe horaire (bande 10e-90e, médiane, maximum, heure
        de pointe), carte des classes et répartition du linéaire. Seules les conduites (PIPE)
        sont retenues. Aucun calcul hydraulique nouveau : tout vient des résultats produits et
        du .inp ; l'habillage passe par core.plot_layout.habiller_figure.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter

from core.carte_habillage import habiller_carte
from core.figures_horaires import enveloppe_horaire
from core.plot_layout import formater_nombre, habiller_figure, sauvegarder_figure

COULEUR_TURQUOISE = "#0fa3b1"
COULEUR_ROUGE = "#dc3c3d"
COULEUR_GRIS = "#9ca3af"


def vc(valeur: float) -> str:
    """Valeur courte en français : « 0,5 », « 1,5 », « 25 »."""
    v = float(valeur)
    decimales = 0 if v.is_integer() else (1 if abs(v * 10 - round(v * 10)) < 1e-9 else 2)
    return formater_nombre(v, decimales)


BORNES_STAGNATION = (0.1, 0.3)
CLES_STAGNATION = (("tres_bas", "#1d4ed8"), ("bas", "#3b82f6"), ("autocurage", "#93c5fd"))


def classes_vitesse(seuils: Dict[str, Any]) -> list:
    """Classes de vitesse de pointe ; le seuil d'autocurage et le seuil haut sont ceux du projet.

    Sous le seuil d'autocurage, les bornes fixes 0,1 et 0,3 m/s ne sont gardées que si elles lui
    sont inférieures : aucune classe vide du type « 0,3 à 0,3 m/s ».
    """
    vmin, vmax = seuils.get("vitesse_min"), seuils.get("vitesse_max")
    if vmin is None or vmax is None:
        raise ValueError("Seuils de vitesse absents du calcul : aucune classe ne peut être tracée.")
    vmin, vmax = float(vmin), float(vmax)
    bornes = [b for b in BORNES_STAGNATION if b < vmin] + [vmin]
    classes = [{"cle": "nul", "max": 0.0, "libelle": "Débit nul", "couleur": COULEUR_GRIS}]
    for i, borne in enumerate(bornes):
        cle, couleur = CLES_STAGNATION[i]
        libelle = f"Moins de {vc(borne)} m/s" if i == 0 else f"{vc(bornes[i - 1])} à {vc(borne)} m/s"
        classes.append({"cle": cle, "max": borne, "libelle": libelle, "couleur": couleur})
    classes.append({"cle": "ok", "max": vmax, "libelle": f"{vc(vmin)} à {vc(vmax)} m/s", "couleur": COULEUR_TURQUOISE})
    classes.append({"cle": "haut", "max": float("inf"), "libelle": f"Plus de {vc(vmax)} m/s", "couleur": COULEUR_ROUGE})
    return classes


def classe_vitesse(valeur: float, classes: list) -> dict:
    if valeur <= 0:
        return classes[0]
    for classe in classes[1:]:
        if valeur <= classe["max"]:
            return classe
    return classes[-1]


def _duree(serie, heures, test) -> float:
    total = 0.0
    for i in range(min(len(serie), len(heures)) - 1):
        if test(serie[i]):
            total += heures[i + 1] - heures[i]
    return total


def pointe_demande(inp_path: str | Path):
    """Heure et débit total demandé maximal, lus dans le .inp (demandes et profils).

    Aucun calcul hydraulique : somme des demandes de base multipliées par le profil, heure par
    heure. Renvoie (heure, débit) ou (None, None).
    """
    texte = Path(inp_path).read_text(encoding="utf-8", errors="replace")

    def section(nom):
        m = re.search(r"\[%s\](.*?)(?=\n\[|\Z)" % nom, texte, re.S | re.I)
        return m.group(1) if m else ""

    motifs: Dict[str, list] = {}
    for ligne in section("PATTERNS").splitlines():
        mots = ligne.split(";")[0].split()
        if len(mots) >= 2:
            try:
                motifs.setdefault(mots[0], []).extend(float(x) for x in mots[1:])
            except ValueError:
                continue
    m = re.search(r"Pattern\s+(\S+)", section("OPTIONS"), re.I)
    defaut = m.group(1) if m else next(iter(motifs), "1")
    multiplicateurs = motifs.get(defaut) or next(iter(motifs.values()), [1.0])

    demandes = []
    for ligne in section("DEMANDS").splitlines():
        mots = ligne.split(";")[0].split()
        if len(mots) >= 2:
            try:
                demandes.append((float(mots[1]), mots[2] if len(mots) >= 3 else defaut))
            except ValueError:
                continue
    for ligne in section("JUNCTIONS").splitlines():
        mots = ligne.split(";")[0].split()
        if len(mots) >= 3:
            try:
                demandes.append((float(mots[2]), mots[3] if len(mots) >= 4 else defaut))
            except ValueError:
                continue

    def facteur(motif, h):
        serie = motifs.get(motif) or multiplicateurs
        return serie[h % len(serie)]

    totaux = [sum(q * facteur(motif, h) for q, motif in demandes) for h in range(len(multiplicateurs))]
    if not totaux:
        return None, None
    h_max = totaux.index(max(totaux))
    return float(h_max), totaux[h_max]


def bilan_vitesses(sim: Dict[str, Any], seuils: Dict[str, Any],
                   geometrie: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Vitesses de pointe par conduite, classes et linéaire.

    ``geometrie`` (sortie de core.figures_horaires.geometrie_reseau) limite aux conduites PIPE
    et fournit longueurs et diamètres ; sans elle, toutes les séries sont classées.
    """
    heures = [float(h) for h in (sim.get("time_hours") or [])]
    series = {str(k): [abs(float(v)) for v in (s or [])] for k, s in (sim.get("link_velocity_ts") or {}).items()}
    types = (geometrie or {}).get("link_types") or {}
    diametres = (geometrie or {}).get("link_diameters") or {}
    longueurs = (geometrie or {}).get("link_lengths") or {}
    if types:
        series = {k: s for k, s in series.items() if types.get(k) == "pipe"}
    vmin, vmax = seuils.get("vitesse_min"), seuils.get("vitesse_max")
    classes = classes_vitesse(seuils)
    lignes = []
    for lid, serie in series.items():
        if not serie:
            continue
        pointe = max(serie)
        classe = classe_vitesse(pointe, classes)
        lignes.append({
            "id": lid,
            "pointe": pointe,
            "moyenne": sum(serie) / len(serie),
            "sous": _duree(serie, heures, lambda v: v < vmin),
            "dessus": _duree(serie, heures, lambda v: v > vmax),
            "classe": classe["cle"],
            "libelle": classe["libelle"],
            "couleur": classe["couleur"],
            "longueur": longueurs.get(lid, 0.0),
            "diametre": diametres.get(lid, 0.0),
        })
    lignes.sort(key=lambda x: (-x["pointe"], x["id"]))
    longueur_par_id = {ligne["id"]: ligne["longueur"] for ligne in lignes}
    repartition = []
    for classe in classes:
        ids = [ligne["id"] for ligne in lignes if ligne["classe"] == classe["cle"]]
        repartition.append({
            "cle": classe["cle"],
            "libelle": classe["libelle"],
            "couleur": classe["couleur"],
            "km": sum(longueur_par_id[i] for i in ids) / 1000.0,
            "n": len(ids),
        })
    return {
        "heures": heures,
        "series": series,
        "lignes": lignes,
        "classes": classes,
        "repartition": repartition,
        "total_km": sum(r["km"] for r in repartition),
    }


def _virgule(ax, y: bool = True) -> None:
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, pos: f"{x:g}".replace(".", ",")))
    if y:
        ax.yaxis.set_major_formatter(FuncFormatter(lambda x, pos: f"{x:g}".replace(".", ",")))


def _axe_temps(ax, heures) -> None:
    fin = max(heures) if heures else 24.0
    if fin <= 0:
        ax.set_xlim(0, 1)
        return
    ticks = list(range(0, int(fin) + 1, 3))
    ax.set_xlim(0, fin)
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{v:g} h" for v in ticks])


def figure_enveloppe_vitesses(bilan: Dict[str, Any], seuils: Dict[str, Any], chemin,
                             pointe: Optional[tuple] = None,
                             titre: str = "Vitesses horaires du réseau") -> str:
    """Enveloppe : bande 10e-90e, médiane et maximum (pas de minimum), heure de pointe annotée."""
    heures, series = bilan["heures"], bilan["series"]
    vmin, vmax = seuils.get("vitesse_min"), seuils.get("vitesse_max")
    env = enveloppe_horaire(series, heures, vmin, vmax)
    points = env["points"]
    p10s = [p["p10"] for p in points]
    meds = [p["med"] for p in points]
    p90s = [p["p90"] for p in points]
    maxs = [p["max"] for p in points]

    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.fill_between(heures, p10s, p90s, color=COULEUR_TURQUOISE, alpha=0.28, lw=0, label="10e au 90e centile")
    ax.plot(heures, maxs, color="#666666", lw=1.2, label="maximum")
    ax.plot(heures, meds, color=COULEUR_TURQUOISE, lw=2.4, label="médiane")
    if min(p10s) < vmin:
        ax.axhline(vmin, color="#fbb315", ls="--", lw=1.0, label=f"Seuil d'autocurage ({vc(vmin)} m/s)")
    if max(maxs) > vmax:
        ax.axhline(vmax, color=COULEUR_ROUGE, ls="--", lw=1.0, label=f"Seuil haut ({vc(vmax)} m/s)")
    hors = []
    if min(p10s) >= vmin:
        hors.append(f"seuil d'autocurage {vc(vmin)} m/s")
    if max(maxs) <= vmax:
        hors.append(f"seuil haut {vc(vmax)} m/s")
    if hors:
        ax.text(0.01, 0.03, " · ".join(hors) + ", hors cadre", transform=ax.transAxes, fontsize=7.5, color="#666666")
    if pointe and pointe[0] is not None:
        i = min(len(heures) - 1, int(pointe[0]))
        ax.axvline(heures[i], color="#333333", lw=0.8, ls=":")
        ax.annotate(f"heure de pointe (débit total maximal) : {heures[i]:g} h",
                    (heures[i], maxs[i]), textcoords="offset points", xytext=(6, 6), fontsize=8)
        sous = sum(1 for s in series.values() if s[i] < vmin)
        dessus = sum(1 for s in series.values() if s[i] > vmax)
        ax.text(0.01, 0.97,
                f"sous le seuil d'autocurage : {sous} conduites\nau-dessus du seuil haut : {dessus} conduites",
                transform=ax.transAxes, va="top", fontsize=8,
                bbox={"facecolor": "white", "edgecolor": "#dddddd", "alpha": 0.9, "boxstyle": "round,pad=0.3"})
    ax.set_xlabel("Temps simulé (h)")
    ax.set_ylabel("Vitesse (m/s)")
    ax.grid(True, ls="--", alpha=0.3)
    _virgule(ax)
    _axe_temps(ax, heures)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8, frameon=False)
    habiller_figure(fig, titre, note_pied=f"{len(series)} conduites · {len(heures)} instants")
    sauvegarder_figure(fig, chemin, dpi=300)
    plt.close(fig)
    return str(chemin)


def figure_carte_vitesses(bilan: Dict[str, Any], geometrie: Dict[str, Any], seuils: Dict[str, Any],
                          chemin, titre: str = "Vitesses de pointe par conduite") -> str:
    """Carte des conduites colorées par classe de vitesse de pointe ; légende hors cadre."""
    classes = bilan["classes"]
    classe_par_id = {ligne["id"]: ligne["classe"] for ligne in bilan["lignes"]}
    coords = (geometrie or {}).get("node_coords") or {}
    types = (geometrie or {}).get("node_types") or {}

    fig, ax = plt.subplots(figsize=(11, 7))
    for segment in (geometrie or {}).get("segments") or []:
        lid, a, b = segment["id"], segment["from"], segment["to"]
        if lid not in classe_par_id or a not in coords or b not in coords:
            continue
        couleur = next(cl["couleur"] for cl in classes if cl["cle"] == classe_par_id[lid])
        ax.plot([coords[a][0], coords[b][0]], [coords[a][1], coords[b][1]], color=couleur, lw=1.8, zorder=2)
    for nid, (x, y) in coords.items():
        if types.get(nid) == "junction":
            ax.scatter([x], [y], s=6, c="#cbd5e1", edgecolors="none", zorder=3)
        else:
            ax.scatter([x], [y], marker="s", s=34, c="#8f97a8", edgecolors="#1e2430", linewidths=0.8, zorder=4)

    handles = []
    for classe in classes:
        n = sum(1 for ligne in bilan["lignes"] if ligne["classe"] == classe["cle"])
        if n:
            handles.append(Line2D([], [], color=classe["couleur"], lw=3, label=f"{classe['libelle']} ({n})"))
    if any(t in ("reservoir", "tank") for t in types.values()):
        handles.append(Line2D([], [], marker="s", ls="", markerfacecolor="#8f97a8",
                              markeredgecolor="#1e2430", markersize=7, label="réservoir, bâche"))
    reseau = {
        "node_coords": coords,
        "segments": [{"link_id": s["id"], "from": s["from"], "to": s["to"], "length_m": s.get("length_m", 0.0)}
                     for s in (geometrie or {}).get("segments") or []],
    }
    ax.set_aspect("equal", adjustable="box")
    habiller_carte(ax, reseau=reseau, legende=None)
    fig.legend(handles=handles, loc="center left", bbox_to_anchor=(0.9, 0.5), fontsize=8, frameon=False)
    ax.text(0.01, 0.99,
            f"{len(bilan['lignes'])} conduites · seuil d'autocurage {vc(seuils['vitesse_min'])} m/s · "
            f"seuil haut {vc(seuils['vitesse_max'])} m/s",
            transform=ax.transAxes, va="top", fontsize=8, color="#666666")
    habiller_figure(fig, titre)
    sauvegarder_figure(fig, chemin, dpi=300)
    plt.close(fig)
    return str(chemin)


def figure_lineaire_vitesses(bilan: Dict[str, Any], chemin,
                            titre: str = "Répartition du linéaire par classe de vitesse de pointe") -> str:
    """Barres horizontales du linéaire par classe : km, pourcentage et effectif écrits."""
    stats = bilan["repartition"]
    total = bilan["total_km"] or 1.0
    fig, ax = plt.subplots(figsize=(10, 4.2))
    for i, ligne in enumerate(stats[::-1]):
        km = ligne["km"]
        ax.barh(i, km, color=ligne["couleur"], height=0.64)
        pct = km / total * 100
        ax.text(km, i, f" {formater_nombre(km, 2 if km < 1 else 1)} km · "
                       f"{formater_nombre(pct, 0 if pct >= 1 else 1)} % · {ligne['n']} conduites",
                va="center", fontsize=8)
    ax.set_yticks(range(len(stats)))
    ax.set_yticklabels([ligne["libelle"] for ligne in stats[::-1]], fontsize=8)
    ax.set_xlabel("Linéaire de conduites (km)")
    ax.set_xlim(0, max([ligne["km"] for ligne in stats] + [0]) * 1.35 or 1)
    ax.grid(True, axis="x", ls="--", alpha=0.3)
    _virgule(ax, y=False)
    habiller_figure(fig, titre, note_pied=f"{len(bilan['lignes'])} conduites · {formater_nombre(total, 1)} km")
    sauvegarder_figure(fig, chemin, dpi=300)
    plt.close(fig)
    return str(chemin)
