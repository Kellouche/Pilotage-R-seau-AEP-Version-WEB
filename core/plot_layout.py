from __future__ import annotations

from typing import Optional, Tuple, Dict, Any

import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from mpl_toolkits.axes_grid1.inset_locator import inset_axes


# --- PROFILS D'EXPORTATION STANDARDS ---
EXPORT_PROFILES = {
    "STANDARD": {
        "show_header": True,
        "show_footer": True,
        "show_legend": True,
        "ratios": [5, 80, 10, 5],  # % Header, Map, Legend, Footer
    },
    "ARTICLE": {
        "show_header": False,
        "show_footer": False,
        "show_legend": True,
        "ratios": [85, 15],  # Map, Legend (légende souvent en bas ou intégrée)
    },
    "THESE": {
        "show_header": False,
        "show_footer": True,
        "show_legend": True,
        "ratios": [80, 15, 5],  # Map, Legend, Footer
    },
    "MINIMAL": {
        "show_header": False,
        "show_footer": False,
        "show_legend": False,
        "ratios": [100],  # Map only
    },
}


def create_flexible_figure(
    profile: str = "STANDARD",
    figsize: Tuple[float, float] = (12, 10),
    dpi: int = 300,
) -> Dict[str, Any]:
    """
    Génère une figure avec un découpage matriciel flexible via GridSpec.
    Retourne un dictionnaire contenant la figure et les axes créés.
    """
    conf = EXPORT_PROFILES.get(profile, EXPORT_PROFILES["STANDARD"])
    show_header = conf.get("show_header", True)
    show_footer = conf.get("show_footer", True)
    show_legend = conf.get("show_legend", True)
    ratios = conf.get("ratios", [5, 80, 10, 5])

    fig = plt.figure(figsize=figsize, dpi=dpi)
    gs = GridSpec(nrows=len(ratios), ncols=1, height_ratios=ratios)
    gs.update(wspace=0.0, hspace=0.05, left=0.05, right=0.95, top=0.95, bottom=0.05)

    axes = {"fig": fig}
    current_row = 0

    if show_header:
        ax_head = fig.add_subplot(gs[current_row])
        ax_head.axis("off")
        axes["header"] = ax_head
        current_row += 1

    ax_map = fig.add_subplot(gs[current_row])
    axes["map"] = ax_map
    current_row += 1

    if show_legend:
        ax_leg = fig.add_subplot(gs[current_row])
        ax_leg.axis("off")
        axes["legend"] = ax_leg
        current_row += 1

    if show_footer:
        ax_foot = fig.add_subplot(gs[current_row])
        ax_foot.axis("off")
        axes["footer"] = ax_foot
        current_row += 1

    return axes


def create_flexible_dual_figure(
    profile: str = "STANDARD",
    figsize: Tuple[float, float] = (16, 10),
    dpi: int = 300,
) -> Dict[str, Any]:
    """
    Génère une figure avec deux zones de dessin côte-à-côte (ax_left, ax_right)
    encadrées par un en-tête, une légende et un pied de page globaux.
    """
    conf = EXPORT_PROFILES.get(profile, EXPORT_PROFILES["STANDARD"])
    show_header = conf.get("show_header", True)
    show_footer = conf.get("show_footer", True)
    show_legend = conf.get("show_legend", True)
    ratios = conf.get("ratios", [5, 80, 10, 5])

    fig = plt.figure(figsize=figsize, dpi=dpi)
    # On crée une grille avec N lignes (selon ratios) et 2 colonnes
    gs = GridSpec(nrows=len(ratios), ncols=2, height_ratios=ratios)
    gs.update(wspace=0.15, hspace=0.1, left=0.05, right=0.95, top=0.95, bottom=0.05)

    axes = {"fig": fig}
    current_row = 0

    if show_header:
        # L'entête occupe les deux colonnes
        ax_head = fig.add_subplot(gs[current_row, :])
        ax_head.axis("off")
        axes["header"] = ax_head
        current_row += 1

    # Zones de dessin principales (côte-à-côte)
    ax_left = fig.add_subplot(gs[current_row, 0])
    ax_right = fig.add_subplot(gs[current_row, 1])
    axes["map"] = ax_left
    axes["graph"] = ax_right
    current_row += 1

    if show_legend:
        # La légende occupe les deux colonnes
        ax_leg = fig.add_subplot(gs[current_row, :])
        ax_leg.axis("off")
        axes["legend"] = ax_leg
        current_row += 1

    if show_footer:
        # Le pied de page occupe les deux colonnes
        ax_foot = fig.add_subplot(gs[current_row, :])
        ax_foot.axis("off")
        axes["footer"] = ax_foot
        current_row += 1

    return axes


def create_standard_figure(has_legend: bool = True) -> Tuple[plt.Figure, plt.Axes, Optional[plt.Axes]]:
    """
    [DÉPRÉCIÉ] Utilisez create_flexible_figure pour les nouveaux développements.
    Gabarit standard 15x10 avec zone dessin 6/8 et zone légende 2/8 si besoin.
    """
    fig = plt.figure(figsize=(15, 10))
    if has_legend:
        gs = fig.add_gridspec(1, 2, width_ratios=[6, 2], wspace=0.03)
        ax = fig.add_subplot(gs[0, 0])
        ax_leg = fig.add_subplot(gs[0, 1])
        ax_leg.axis("off")
        return fig, ax, ax_leg
    ax = fig.add_subplot(1, 1, 1)
    return fig, ax, None


def apply_standard_layout(fig: plt.Figure) -> None:
    fig.subplots_adjust(left=0.04, right=0.98, bottom=0.08, top=0.94, wspace=0.02)


def create_dual_figure() -> Tuple[plt.Figure, plt.Axes, plt.Axes]:
    """
    Gabarit 15x10.5 pour deux graphes de même taille.
    """
    fig = plt.figure(figsize=(15, 10.5))
    gs = fig.add_gridspec(1, 2, width_ratios=[1, 1], wspace=0.08)
    ax_left = fig.add_subplot(gs[0, 0])
    ax_right = fig.add_subplot(gs[0, 1])
    return fig, ax_left, ax_right


def apply_dual_layout(fig: plt.Figure) -> None:
    fig.subplots_adjust(left=0.04, right=0.98, bottom=0.07, top=0.95, wspace=0.08)


def tighten_axes(ax: plt.Axes, x_pad: float = 0.02, y_pad: float = 0.04) -> None:
    ax.margins(x=x_pad, y=y_pad)


def add_slim_colorbar(
    ax: plt.Axes,
    mappable,
    label: str,
    width: str = "2.2%",
    pad: float = 0.6,
    ticksize: int = 8,
):
    """
    Ajoute une barre de couleur verticale fine à droite de l'axe principal.
    """
    cax = inset_axes(
        ax,
        width=width,
        height="92%",
        loc="center right",
        bbox_to_anchor=(pad, 0.0, 1, 1),
        bbox_transform=ax.transAxes,
        borderpad=0,
    )
    cbar = plt.colorbar(mappable, cax=cax)
    cbar.set_label(label, fontsize=9)
    cbar.ax.tick_params(labelsize=ticksize)
    return cbar


def move_legend_to_axis(ax: plt.Axes, ax_leg: Optional[plt.Axes], loc: str = "upper left", fontsize: float = 9):
    if ax_leg is None:
        return ax.legend(loc=loc, fontsize=fontsize)
    handles, labels = ax.get_legend_handles_labels()
    if not handles:
        return None
    leg = ax_leg.legend(handles, labels, loc=loc, frameon=True, fontsize=fontsize)
    if ax.get_legend():
        ax.get_legend().remove()
    ax_leg.axis("off")
    return leg
