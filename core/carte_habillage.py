"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-18
Date de modification : 2026-12-18
Objet : Habillage commun des cartes de publication (matplotlib) : grille graduée en
        coordonnées complètes (séparateur de milliers français, jamais « 1e6 »),
        échelle graphique à pas rond sur fond blanc dans un coin sans réseau, flèche
        du nord, légende et note d'unité. Un seul point d'appel : habiller_carte,
        réexporté par core.plot_layout. Échelle et nord ne sont dessinés que si les
        coordonnées sont métriques (règle d'unité partagée avec l'application).
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional, Sequence

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.ticker import FuncFormatter

COULEUR_TRAIT = "#111827"
COULEUR_TEXTE = "#4b5563"
FOND_ECHELLE = "#ffffff"
SEPARATEUR_MILLIERS = "\u202f"
NOTE_UNITE = "Coordonnées sans unité vérifiée : échelle et orientation non garanties"

COINS = ("bas-gauche", "bas-droite", "haut-gauche", "haut-droite")


def formater_coordonnee(valeur: float, position: int = None) -> str:
    """Coordonnée entière avec séparateur de milliers français (espace fine insécable)."""
    try:
        entier = int(round(float(valeur)))
    except (TypeError, ValueError):
        return str(valeur)
    texte = f"{abs(entier):,}".replace(",", SEPARATEUR_MILLIERS)
    return ("\u2212" if entier < 0 else "") + texte


def formater_valeur(valeur: float, decimales: int = 0) -> str:
    """Nombre à la française (virgule décimale, séparateur de milliers)."""
    try:
        nombre = float(valeur)
    except (TypeError, ValueError):
        return str(valeur)
    entier, _, decimale = f"{nombre:.{decimales}f}".partition(".")
    signe = "\u2212" if entier.startswith("-") else ""
    entier = entier.lstrip("-")
    groupes = f"{int(entier):,}".replace(",", SEPARATEUR_MILLIERS) if entier else "0"
    return signe + groupes + ("," + decimale if decimale else "")


def grille_coordonnees(ax: plt.Axes) -> None:
    """Graduations en coordonnées complètes sur les deux axes, sans décalage « 1e6 »."""
    formateur = FuncFormatter(formater_coordonnee)
    ax.xaxis.set_major_formatter(formateur)
    ax.yaxis.set_major_formatter(formateur)
    ax.grid(True, alpha=0.18, linestyle="--")


def pas_rond(brut: float) -> float:
    """Pas rond (1, 2 ou 5 × 10^k) proche de la valeur demandée, comme hp-plan-outils.js."""
    if brut is None or brut <= 0:
        return 1.0
    puissance = 10 ** int(math.floor(math.log10(brut)))
    reste = brut / puissance
    facteur = 1 if reste < 1.5 else 2 if reste < 3.5 else 5 if reste < 7.5 else 10
    return facteur * puissance


def _etendue(ax: plt.Axes):
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    return x0, x1, y0, y1


def _points_reseau(reseau: Optional[Dict[str, Any]]) -> list:
    """Points occupés par le réseau : nœuds et échantillons le long des conduites."""
    if not reseau:
        return []
    points = []
    for xy in (reseau.get("node_coords") or {}).values():
        try:
            points.append((float(xy["x"]), float(xy["y"])) if isinstance(xy, dict) else (float(xy[0]), float(xy[1])))
        except (TypeError, ValueError, KeyError, IndexError):
            continue
    for segment in reseau.get("segments") or []:
        try:
            x1, y1 = float(segment["x1"]), float(segment["y1"])
            x2, y2 = float(segment["x2"]), float(segment["y2"])
        except (KeyError, TypeError, ValueError):
            continue
        for fraction in (0.0, 0.25, 0.5, 0.75, 1.0):
            points.append((x1 + (x2 - x1) * fraction, y1 + (y2 - y1) * fraction))
    return points


def _occupation(points, xlim, ylim, nx: int = 30, ny: int = 30) -> list:
    """Grille d'occupation du réseau (nombre de points par case)."""
    x0, x1 = xlim
    y0, y1 = ylim
    if x1 <= x0 or y1 <= y0:
        return [[0] * nx for _ in range(ny)]
    grille = [[0] * nx for _ in range(ny)]
    for x, y in points:
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            continue
        ix = min(nx - 1, max(0, int((x - x0) / (x1 - x0) * nx)))
        iy = min(ny - 1, max(0, int((y - y0) / (y1 - y0) * ny)))
        grille[iy][ix] += 1
    return grille


def _encombrement(grille, rect) -> int:
    """Nombre de points du réseau dans un rectangle exprimé en fractions d'axes."""
    gx0, gy0, gx1, gy1 = rect
    ny, nx = len(grille), len(grille[0])
    ix0, ix1 = int(gx0 * nx), max(int(gx0 * nx) + 1, int(gx1 * nx))
    iy0, iy1 = int(gy0 * ny), max(int(gy0 * ny) + 1, int(gy1 * ny))
    return sum(
        grille[iy][ix]
        for iy in range(max(0, iy0), min(iy1, ny))
        for ix in range(max(0, ix0), min(ix1, nx))
    )


def _rects_coins(largeur: float, hauteur: float, marge: float = 0.02) -> Dict[str, tuple]:
    return {
        "bas-gauche": (marge, marge, marge + largeur, marge + hauteur),
        "bas-droite": (1 - marge - largeur, marge, 1 - marge, marge + hauteur),
        "haut-gauche": (marge, 1 - marge - hauteur, marge + largeur, 1 - marge),
        "haut-droite": (1 - marge - largeur, 1 - marge - hauteur, 1 - marge, 1 - marge),
    }


def choisir_coin(points, xlim, ylim, largeur_norm: float, hauteur_norm: float,
                 coins: Sequence[str] = COINS) -> tuple:
    """Coin le moins encombré pour un rectangle (échelle, nord), sans réseau ni symbole."""
    grille = _occupation(points, xlim, ylim)
    rects = _rects_coins(largeur_norm, hauteur_norm)
    scores = {coin: _encombrement(grille, rects[coin]) for coin in coins}
    return min(coins, key=lambda c: (scores[c], COINS.index(c))), scores


def coin_le_plus_libre(points, coins: Sequence[str] = COINS) -> str:
    """Coin (quart de la carte) qui contient le moins de points du réseau."""
    liste = list(points or [])
    if not liste:
        return "bas-gauche"
    xs = [p[0] for p in liste]
    ys = [p[1] for p in liste]
    return choisir_coin(liste, (min(xs), max(xs)), (min(ys), max(ys)), 0.2, 0.2, coins)[0]


def ajouter_echelle(ax: plt.Axes, coin: str = "bas-gauche", longueur: Optional[float] = None) -> float:
    """Échelle graphique à pas rond, sur fond blanc, dans le coin demandé."""
    x0, x1, y0, y1 = _etendue(ax)
    xspan, yspan = x1 - x0, y1 - y0
    if xspan <= 0 or yspan <= 0:
        return 0.0
    longueur = longueur or pas_rond(0.16 * xspan)
    if longueur <= 0:
        return 0.0
    gauche = coin.endswith("gauche")
    bas = coin.startswith("bas")
    x = (x0 + 0.04 * xspan) if gauche else (x1 - 0.04 * xspan - longueur)
    y = (y0 + 0.05 * yspan) if bas else (y1 - 0.06 * yspan)

    # Fond blanc opaque couvrant la barre et son libellé (posé hors du réseau).
    ax.add_patch(Rectangle(
        (x - 0.012 * xspan, y - 0.022 * yspan),
        longueur + 0.024 * xspan, 0.055 * yspan,
        facecolor=FOND_ECHELLE, edgecolor="none", alpha=1.0, zorder=11,
    ))
    ax.plot([x, x + longueur], [y, y], color=COULEUR_TRAIT, lw=2.6, solid_capstyle="butt", zorder=12)
    for t in (x, x + longueur):
        ax.plot([t, t], [y - 0.007 * yspan, y + 0.007 * yspan], color=COULEUR_TRAIT, lw=2.0, zorder=12)
    ax.text(
        x + longueur / 2, y + 0.011 * yspan, formater_valeur(longueur) + " m",
        ha="center", va="bottom", fontsize=8.5, color=COULEUR_TRAIT, zorder=12,
    )
    return longueur


def ajouter_nord(ax: plt.Axes, coin: str = "haut-droite") -> None:
    """Flèche du nord (toujours vers le haut), sur fond blanc, dans le coin demandé."""
    x = 0.95 if coin.endswith("droite") else 0.05
    y = 0.12 if coin.startswith("bas") else 0.82
    ax.add_patch(Rectangle(
        (x - 0.028, y - 0.02), 0.056, 0.16,
        transform=ax.transAxes, facecolor=FOND_ECHELLE, edgecolor="none", alpha=1.0, zorder=12,
    ))
    ax.annotate("", xy=(x, y + 0.08), xytext=(x, y), xycoords="axes fraction",
                arrowprops=dict(arrowstyle="-|>", color=COULEUR_TRAIT, lw=2.0, mutation_scale=18), zorder=13)
    ax.text(x, y + 0.095, "N", transform=ax.transAxes, ha="center", va="bottom",
            fontsize=11, fontweight="bold", color=COULEUR_TRAIT, zorder=13)


def note_unite(ax: plt.Axes) -> None:
    ax.text(
        0.5, -0.12, NOTE_UNITE,
        transform=ax.transAxes, ha="center", va="top", fontsize=8, color=COULEUR_TEXTE,
    )


def placer_etiquette(x, y, texte, places, xlim, ylim):
    """Position d'une étiquette qui ne chevauche pas les précédentes et reste dans le cadre."""
    x0, x1 = xlim
    y0, y1 = ylim
    xspan, yspan = (x1 - x0) or 1.0, (y1 - y0) or 1.0
    lignes = texte.splitlines() or [texte]
    largeur = max(len(ligne) for ligne in lignes) * 0.0085 * xspan
    hauteur = len(lignes) * 0.028 * yspan
    candidats = (
        (0.015, 0.02), (0.015, -0.05), (-0.015, 0.02), (-0.015, -0.05),
        (0.015, 0.07), (-0.015, 0.07), (0.015, -0.10), (-0.015, -0.10),
    )
    marge_x, marge_y = 0.01 * xspan, 0.01 * yspan
    for dx, dy in candidats:
        ex = min(max(x + dx * xspan, x0 + marge_x), x1 - marge_x - largeur)
        ey = min(max(y + dy * yspan, y0 + marge_y), y1 - marge_y - hauteur)
        rect = (ex, ey, largeur, hauteur)
        chevauche = any(
            not (rect[0] + rect[2] < r[0] or rect[0] > r[0] + r[2] or rect[1] + rect[3] < r[1] or rect[1] > r[1] + r[3])
            for r in places
        )
        if not chevauche:
            places.append(rect)
            return ex, ey
    return x, y


def unite_reseau(reseau: Optional[Dict[str, Any]]) -> str:
    """Unité d'un réseau {node_coords, segments:[{link_id, from, to, length_m}]}."""
    if not reseau:
        return ""
    from core.plot_layout import unite_plan

    segments = [
        {"pipe_id": seg.get("link_id"), "length_m": seg.get("length_m")}
        for seg in reseau.get("segments", [])
    ]
    liens = [
        {"id": seg.get("link_id"), "from": seg.get("from"), "to": seg.get("to")}
        for seg in reseau.get("segments", [])
    ]
    return unite_plan(reseau.get("node_coords", {}), liens, segments)


def habiller_carte(
    ax: plt.Axes,
    reseau: Optional[Dict[str, Any]] = None,
    unite: Optional[str] = None,
    legende=None,
    echelle: bool = True,
    nord: bool = True,
    note: bool = True,
    position_legende: str = "upper right",
    taille_legende: float = 8.5,
    coins_reserves: Sequence[str] = (),
) -> Dict[str, Any]:
    """Habille une carte de publication : grille complète, échelle, nord et légende.

    Échelle et nord ne sont dessinés que si l'unité est métrique ; sinon la note
    « Coordonnées sans unité vérifiée… » est écrite en pied de carte.
    """
    grille_coordonnees(ax)
    if unite is None:
        unite = unite_reseau(reseau)

    points = []
    if reseau:
        points = list((reseau.get("node_coords") or {}).values())

    resultat = {"unite": unite, "echelle": False, "nord": False}
    if unite == "m":
        xlim, ylim = ax.get_xlim(), ax.get_ylim()
        xspan = (xlim[1] - xlim[0]) or 1.0
        disponibles = [c for c in COINS if c not in set(coins_reserves)] or list(COINS)
        longueur = pas_rond(0.16 * xspan)
        coin_echelle, _ = choisir_coin(points, xlim, ylim, longueur / xspan + 0.035, 0.075, disponibles)
        if echelle:
            resultat["longueur_echelle"] = ajouter_echelle(ax, coin=coin_echelle, longueur=longueur)
            resultat["coin_echelle"] = coin_echelle
            resultat["echelle"] = True
        if nord:
            restants = [c for c in disponibles if c != coin_echelle] or disponibles
            coin_nord, _ = choisir_coin(points, xlim, ylim, 0.07, 0.16, restants)
            ajouter_nord(ax, coin=coin_nord)
            resultat["coin_nord"] = coin_nord
            resultat["nord"] = True
    elif note:
        note_unite(ax)

    if legende:
        ax.legend(
            handles=legende, loc=position_legende, fontsize=taille_legende,
            framealpha=0.95, fancybox=False, edgecolor="#cccccc",
        )
    return resultat
