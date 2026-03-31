"""
Fonctions orphelines déplacées depuis core/export_apply.py

Raison: Utilitaires de style jamais appelés dans le projet.
apply_export_settings et load_export_settings étaient des alias rétro-compatibles.
Audit: 2026-03-29
"""
from typing import Dict, Any, Optional, Tuple
from contextlib import contextmanager

import matplotlib as mpl
import matplotlib.pyplot as plt


# Note: ces fonctions dépendent de core.export_apply.load_style et get_color_palette.
# Elles ne sont pas auto-suffisantes et nécessitent le contexte du projet.


def get_color(index: int, style: Optional[Dict] = None, style_name: Optional[str] = None) -> str:
    """Retourne la couleur de la palette pour un index donné (cyclique)."""
    from core.export_apply import get_color_palette
    palette = get_color_palette(style, style_name)
    return palette[index % len(palette)]


def get_dpi(style: Optional[Dict] = None, style_name: Optional[str] = None) -> int:
    """Retourne le DPI du style."""
    from core.export_apply import load_style
    cfg = style or load_style(style_name)
    return cfg["image_quality"]["dpi"]


def apply_export_settings(
    fig: plt.Figure,
    ax: Optional[plt.Axes] = None,
    config: Optional[Dict[str, Any]] = None,
    strip_title: bool = True,
    strip_branding: bool = True,
) -> plt.Figure:
    """Rétro-compatibilité : délègue à apply_style()."""
    from core.export_apply import apply_style
    return apply_style(fig, ax, style=config)


@contextmanager
def export_context(
    figsize: Optional[Tuple[float, float]] = None,
    style_name: Optional[str] = None,
    style: Optional[Dict[str, Any]] = None,
):
    """Context manager qui crée une figure pré-configurée avec un style."""
    from core.export_apply import load_style, apply_style
    cfg = style or load_style(style_name)
    layout = cfg["layout"]
    if figsize is None:
        figsize = (layout["figure_width"], layout["figure_height"])
    fig, ax = plt.subplots(figsize=figsize)
    apply_style(fig, ax, style=cfg)
    yield fig, ax


def apply_colors_to_lines(
    ax: plt.Axes,
    style: Optional[Dict[str, Any]] = None,
    style_name: Optional[str] = None,
) -> None:
    """Re-colorise toutes les lignes d'un axe avec la palette du style."""
    from core.export_apply import load_style, get_color_palette
    cfg = style or load_style(style_name)
    palette = get_color_palette(cfg)
    line_styles = cfg["color_scheme"]["line_styles"]
    marker_styles = cfg["color_scheme"]["marker_styles"]
    lines = ax.get_lines()
    for i, line in enumerate(lines):
        line.set_color(palette[i % len(palette)])
        line.set_linestyle(line_styles[i % len(line_styles)])
        if line.get_marker() and line.get_marker() != "None":
            line.set_marker(marker_styles[i % len(marker_styles)])


def apply_colors_to_bars(
    ax: plt.Axes,
    style: Optional[Dict[str, Any]] = None,
    style_name: Optional[str] = None,
) -> None:
    """Re-colorise les barres d'un barplot avec la palette du style."""
    from core.export_apply import load_style, get_color_palette
    cfg = style or load_style(style_name)
    palette = get_color_palette(cfg)
    for i, patch in enumerate(ax.patches):
        patch.set_facecolor(palette[i % len(palette)])
        patch.set_edgecolor("white")
        patch.set_linewidth(0.8)


def translate_label(label: str) -> str:
    """Traduit un label français en anglais."""
    from core.export_apply import LABEL_MAP
    return LABEL_MAP.get(label, label)


def load_export_settings(style_name: Optional[str] = None):
    """Alias rétro-compatible de load_style."""
    from core.export_apply import load_style
    return load_style(style_name)
