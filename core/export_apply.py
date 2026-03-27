"""
Module d'export multi-styles pour tous les graphiques HydroPilot.

Charge les styles depuis styles_figures.json et les applique
de manière centralisée à toute figure matplotlib avant sauvegarde.

3 styles disponibles :
    - publication : anglais, sans titre, 300 DPI, palette colorblind-safe
    - dashboard   : français, titres visibles, 150 DPI, palette vive
    - rapport     : français, branding, 300 DPI, style formel

Usage:
    from core.export_apply import load_style, apply_style, export_figure, list_styles

    # Lister les styles
    print(list_styles())  # ['publication', 'dashboard', 'rapport']

    # Charger un style
    cfg = load_style("publication")

    # Appliquer sur une figure existante
    apply_style(fig, ax, style_name="publication")

    # Exporter directement
    export_figure(fig, "output.png", style_name="dashboard")

    # Context manager
    with export_context(style_name="rapport") as (fig, ax):
        ax.plot(x, y)
        export_figure(fig, "output.png", style_name="rapport")
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use('Agg')

import matplotlib.pyplot as plt
import matplotlib as mpl

# ── Chemins ─────────────────────────────────────────────────────────────────
_STYLES_PATH = Path(__file__).resolve().parent.parent / "styles_figures.json"
_LEGACY_PATH = Path(__file__).resolve().parent.parent / "config" / "export_settings.json"

_STYLES_CACHE: Optional[Dict[str, Any]] = None
_DEFAULT_STYLE = "publication"


def load_all_styles(path: Optional[str | Path] = None) -> Dict[str, Any]:
    """
    Charge le fichier styles_figures.json complet (tous les styles).

    Args:
        path: Chemin alternatif. Par défaut styles_figures.json à la racine.

    Returns:
        Dictionnaire {style_name: style_config}
    """
    global _STYLES_CACHE
    if _STYLES_CACHE is not None and path is None:
        return _STYLES_CACHE

    styles_path = Path(path) if path else _STYLES_PATH
    if not styles_path.exists():
        raise FileNotFoundError(f"Fichier de styles introuvable: {styles_path}")

    with styles_path.open("r", encoding="utf-8") as f:
        _STYLES_CACHE = json.load(f)

    return _STYLES_CACHE


def list_styles(path: Optional[str | Path] = None) -> List[str]:
    """Retourne la liste des noms de styles disponibles."""
    styles = load_all_styles(path)
    return [k for k in styles if not k.startswith("_")]


def load_style(
    style_name: Optional[str] = None,
    path: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """
    Charge un style par son nom.

    Args:
        style_name: Nom du style ("publication", "dashboard", "rapport").
                    Si None, utilise le style par défaut (publication).
        path: Chemin vers styles_figures.json.

    Returns:
        Configuration complète du style.
    """
    styles = load_all_styles(path)
    name = style_name or _DEFAULT_STYLE

    if name not in styles:
        available = list_styles(path)
        raise ValueError(
            f"Style '{name}' introuvable. Styles disponibles: {available}"
        )

    return styles[name]


# ── Fonctions utilitaires sur un style ──────────────────────────────────────

def get_color_palette(style: Optional[Dict] = None, style_name: Optional[str] = None) -> List[str]:
    """Retourne la liste de couleurs de la palette du style."""
    cfg = style or load_style(style_name)
    return cfg["color_scheme"]["colors"]


def get_color(index: int, style: Optional[Dict] = None, style_name: Optional[str] = None) -> str:
    """Retourne la couleur de la palette pour un index donné (cyclique)."""
    palette = get_color_palette(style, style_name)
    return palette[index % len(palette)]


def get_dpi(style: Optional[Dict] = None, style_name: Optional[str] = None) -> int:
    """Retourne le DPI du style."""
    cfg = style or load_style(style_name)
    return cfg["image_quality"]["dpi"]


# ── Application d'un style à une figure ─────────────────────────────────────

def apply_style(
    fig: plt.Figure,
    ax: Optional[plt.Axes] = None,
    style_name: Optional[str] = None,
    style: Optional[Dict[str, Any]] = None,
) -> plt.Figure:
    """
    Applique TOUS les réglages d'un style à une figure matplotlib.

    Modifie la figure in-place :
    - Polices, grilles, épaisseurs, antialiasing
    - Supprime titre/branding si le style l'exige
    - Applique les marges et le fond
    - Traduit en anglais si style['language']['locale'] == 'en'

    Args:
        fig: Figure matplotlib à modifier
        ax: Axe principal (si None, prend le premier)
        style_name: Nom du style à appliquer
        style: Configuration de style déjà chargée (prioritaire sur style_name)

    Returns:
        La figure modifiée
    """
    cfg = style or load_style(style_name)
    layout = cfg["layout"]
    quality = cfg["image_quality"]
    fonts = cfg["fonts"]
    scheme = cfg["color_scheme"]
    lang = cfg.get("language", {})
    is_english = lang.get("locale", "fr") == "en"

    # ── Polices globales ────────────────────────────────────────────────────
    mpl.rcParams.update({
        "font.family": fonts["family"],
        "font.size": fonts["tick_size"],
        "axes.titlesize": fonts["title_size"],
        "axes.titleweight": fonts["title_weight"],
        "axes.labelsize": fonts["label_size"],
        "axes.labelweight": fonts["label_weight"],
        "xtick.labelsize": fonts["tick_size"],
        "ytick.labelsize": fonts["tick_size"],
        "legend.fontsize": fonts["legend_size"],
        "legend.framealpha": 0.95,
        "legend.edgecolor": "#cccccc",
        "legend.fancybox": False,
        "axes.linewidth": layout["axes_linewidth"],
        "grid.alpha": layout["grid_alpha"],
        "grid.linewidth": layout["grid_linewidth"],
        "lines.antialiased": quality["antialiasing"],
        "text.antialiased": quality["antialiasing"],
        "patch.antialiased": quality["antialiasing"],
        "text.color": scheme["text_color"],
        "axes.edgecolor": layout["spine_color"],
        "axes.labelcolor": scheme["text_color"],
        "xtick.color": scheme["text_color"],
        "ytick.color": scheme["text_color"],
    })

    # ── Titre / header / footer / branding : visibilité via set_visible ──
    show_title = layout.get("show_title", True)
    show_header = layout.get("show_header", True)
    show_footer = layout.get("show_footer", True)
    show_branding = layout.get("show_branding", True)

    # Chercher les éléments tagués créés par _generate_high_res_curve
    for txt in fig.texts:
        tag = getattr(txt, '_element_tag', None)
        if tag == 'header':
            txt.set_visible(show_header)
        elif tag == 'footer':
            txt.set_visible(show_footer)
        elif tag == 'branding':
            txt.set_visible(show_branding)

    for a in fig.axes:
        if a.get_title():
            title_obj = a.title
            tag = getattr(title_obj, '_element_tag', None)
            if tag == 'title' or not tag:
                title_obj.set_visible(show_title)

    # Ancien comportement fallback si pas d'éléments tagués
    if not show_title:
        has_tagged = any(getattr(t, '_element_tag', None) == 'title' for a in fig.axes for t in [a.title])
        if not has_tagged:
            fig.suptitle("")
            for a in fig.axes:
                a.set_title("")

    if not show_branding:
        has_tagged_branding = any(getattr(t, '_element_tag', None) == 'branding' for t in fig.texts)
        if not has_tagged_branding:
            for a in fig.axes:
                for child in a.get_children():
                    try:
                        if hasattr(child, "get_text"):
                            txt = child.get_text()
                            if "HydroPilot" in txt or "Kellouche" in txt:
                                child.set_text("")
                    except Exception:
                        pass
            for text_obj in fig.texts:
                try:
                    t = text_obj.get_text()
                    if "HydroPilot" in t or "Kellouche" in t:
                        text_obj.set_text("")
                except Exception:
                    pass

    # ── Traduction anglais si demandé ───────────────────────────────────────
    if is_english:
        axes = [ax] if ax is not None else list(fig.axes)
        for a in axes:
            _translate_axis_labels(a)

    # ── Grille, spines ──────────────────────────────────────────────────────
    axes = [ax] if ax is not None else list(fig.axes)
    for a in axes:
        a.grid(
            True,
            alpha=layout["grid_alpha"],
            linestyle=layout["grid_linestyle"],
            linewidth=layout["grid_linewidth"],
            color=scheme["grid_color"],
        )
        for spine in a.spines.values():
            spine.set_linewidth(layout["axes_linewidth"])
            spine.set_edgecolor(layout["spine_color"])

    # ── Fond blanc ──────────────────────────────────────────────────────────
    fig.patch.set_facecolor(quality["facecolor"])
    for a in axes:
        a.set_facecolor(quality["facecolor"])

    # ── Marges ──────────────────────────────────────────────────────────────
    fig.subplots_adjust(
        left=layout["left_margin"],
        right=layout["right_margin"],
        bottom=layout["bottom_margin"],
        top=layout["top_margin"],
    )

    return fig


# ── Alias rétro-compatible ──────────────────────────────────────────────────
def apply_export_settings(
    fig: plt.Figure,
    ax: Optional[plt.Axes] = None,
    config: Optional[Dict[str, Any]] = None,
    strip_title: bool = True,
    strip_branding: bool = True,
) -> plt.Figure:
    """Rétro-compatibilité : délègue à apply_style()."""
    return apply_style(fig, ax, style=config)


# ── Export d'une figure ─────────────────────────────────────────────────────

def export_figure(
    fig: plt.Figure,
    output_path: str | Path,
    style_name: Optional[str] = None,
    style: Optional[Dict[str, Any]] = None,
    dpi: Optional[int] = None,
    close: bool = True,
    # Rétro-compatibilité
    config: Optional[Dict[str, Any]] = None,
) -> Path:
    """
    Sauvegarde une figure avec TOUS les réglages du style choisi.

    Args:
        fig: Figure matplotlib
        output_path: Chemin de sortie (PNG, PDF, SVG, EPS)
        style_name: Nom du style ("publication", "dashboard", "rapport")
        style: Configuration déjà chargée (prioritaire)
        dpi: DPI spécifique (par défaut celui du style)
        close: Fermer la figure après sauvegarde

    Returns:
        Chemin du fichier généré
    """
    cfg = style or config or load_style(style_name)
    quality = cfg["image_quality"]

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    effective_dpi = dpi or quality["dpi"]

    fig.savefig(
        out,
        dpi=effective_dpi,
        facecolor=quality["facecolor"],
        edgecolor=quality["edgecolor"],
        bbox_inches=quality["bbox_inches"],
        pad_inches=quality["pad_inches"],
    )

    if close:
        plt.close(fig)

    return out


# ── Context manager ─────────────────────────────────────────────────────────

@contextmanager
def export_context(
    figsize: Optional[Tuple[float, float]] = None,
    style_name: Optional[str] = None,
    style: Optional[Dict[str, Any]] = None,
):
    """
    Context manager qui crée une figure pré-configurée avec un style.

    Usage:
        with export_context(style_name="publication") as (fig, ax):
            ax.plot(x, y)
            export_figure(fig, "output.png", style_name="publication")
    """
    cfg = style or load_style(style_name)
    layout = cfg["layout"]

    if figsize is None:
        figsize = (layout["figure_width"], layout["figure_height"])

    fig, ax = plt.subplots(figsize=figsize)
    apply_style(fig, ax, style=cfg)

    yield fig, ax


# ── Colorisation de courbes / barres ────────────────────────────────────────

def apply_colors_to_lines(
    ax: plt.Axes,
    style: Optional[Dict[str, Any]] = None,
    style_name: Optional[str] = None,
) -> None:
    """Re-colorise toutes les lignes d'un axe avec la palette du style."""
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
    cfg = style or load_style(style_name)
    palette = get_color_palette(cfg)

    for i, patch in enumerate(ax.patches):
        patch.set_facecolor(palette[i % len(palette)])
        patch.set_edgecolor("white")
        patch.set_linewidth(0.8)


# ── Traduction automatique ──────────────────────────────────────────────────

_TRANSLATIONS_FR_EN = {
    "Distance depuis la source": "Distance from source",
    "Chute de pression cumulée": "Cumulative head loss",
    "PDC cumulée": "Cumulative head loss",
    "Pression au nœud": "Node pressure",
    "Pression": "Pressure",
    "Vitesse": "Velocity",
    "Temps": "Time",
    "Débit": "Flow rate",
    "Longueur": "Length",
    "Profondeur": "Depth",
    "Élévation": "Elevation",
    "Heure": "Hour",
    "Scénario": "Scenario",
    "Référence": "Reference",
    "Zone de conformité": "Compliance zone",
    "Seuil min": "Min threshold",
    "Seuil max": "Max threshold",
    "Source": "Source",
    "Profil": "Profile",
    "Profils": "Profiles",
    "pas de temps": "time step",
    "où": "where",
    "est maximal": "is maximum",
    "sur 24h": "over 24h",
    "Relevé à": "Recorded at",
}


def translate_label(text: str) -> str:
    """Traduit un label français vers anglais."""
    result = text
    for fr, en in _TRANSLATIONS_FR_EN.items():
        result = result.replace(fr, en)
    return result


def _translate_axis_labels(ax: plt.Axes) -> None:
    """Traduit les labels des axes d'un graphe vers l'anglais (interne)."""
    xlabel = ax.get_xlabel()
    ylabel = ax.get_ylabel()
    title = ax.get_title()

    if xlabel:
        ax.set_xlabel(translate_label(xlabel))
    if ylabel:
        ax.set_ylabel(translate_label(ylabel))
    if title:
        ax.set_title(translate_label(title))

    legend = ax.get_legend()
    if legend:
        for text in legend.get_texts():
            text.set_text(translate_label(text.get_text()))


# ── Rétro-compatibilité : ancien chemin config/export_settings.json ─────────

def load_export_settings(config_path: Optional[str | Path] = None) -> Dict[str, Any]:
    """
    Rétro-compatibilité. Charge un style ou un ancien fichier de config.
    Si config_path pointe vers styles_figures.json, retourne le style 'publication'.
    """
    if config_path is not None:
        p = Path(config_path)
        if p.exists():
            with p.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if "publication" in data:
                return data["publication"]
            return data

    return load_style("publication")
