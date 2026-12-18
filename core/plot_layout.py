"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-18
Objet : Gabarits et habillage centralisés des figures du calcul (marges, grilles, titres,
        notes de pied et signature en pied). Un seul thème et un seul point de pose de la
        signature pour toutes les figures produites par les calculs et les profils.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from matplotlib.text import Text
from matplotlib.ticker import FuncFormatter
from mpl_toolkits.axes_grid1.inset_locator import inset_axes

from core.carte_habillage import ajouter_echelle, ajouter_nord, grille_coordonnees, habiller_carte  # noqa: F401 (réexport)


# --- THÈME UNIQUE DES FIGURES DU CALCUL ---
THEME_FIGURE: Dict[str, Any] = {
    "police": "DejaVu Sans",
    "couleur_texte": "#111827",
    "couleur_texte_secondaire": "#4b5563",
    "couleur_signature": "#6b7280",
    "couleur_grille": "#cbd5e1",
    "couleur_axe": "#64748b",
    "couleur_fond": "#ffffff",
    "taille_titre": 12.5,
    "taille_sous_titre": 11,
    "taille_axe": 10.5,
    "taille_coches": 9,
    "taille_legende": 9,
    "taille_note": 8.5,
    "taille_signature": 8.5,
    "alpha_grille": 0.3,
    "style_grille": "-",
    "epaisseur_grille": 0.5,
    "marge_pied_figure": 0.008,
}


def configurer_style_figure() -> None:
    """Applique le thème unique aux réglages matplotlib globaux."""
    mpl.rcParams.update({
        "font.family": THEME_FIGURE["police"],
        "axes.unicode_minus": False,
        "axes.titleweight": "bold",
        "axes.labelweight": "normal",
        "figure.titleweight": "bold",
        "axes.linewidth": 1.0,
        "grid.alpha": THEME_FIGURE["alpha_grille"],
        "grid.linestyle": THEME_FIGURE["style_grille"],
        "grid.linewidth": THEME_FIGURE["epaisseur_grille"],
        "text.color": THEME_FIGURE["couleur_texte"],
        "axes.labelcolor": THEME_FIGURE["couleur_texte"],
        "axes.edgecolor": THEME_FIGURE["couleur_axe"],
        "xtick.color": THEME_FIGURE["couleur_texte_secondaire"],
        "ytick.color": THEME_FIGURE["couleur_texte_secondaire"],
        "legend.framealpha": 0.95,
        "legend.edgecolor": "#cccccc",
        "legend.fancybox": False,
        "figure.facecolor": THEME_FIGURE["couleur_fond"],
        "savefig.facecolor": THEME_FIGURE["couleur_fond"],
    })


def formater_nombre(valeur: Any, decimales: int = 1) -> str:
    """Formate un nombre à la française (virgule décimale)."""
    try:
        nombre = float(valeur)
    except (TypeError, ValueError):
        return str(valeur)
    if nombre != nombre:
        return "donnée indisponible"
    entier, _, decimale = f"{abs(nombre):.{decimales}f}".partition(".")
    entier = f"{int(entier):,}".replace(",", "\u202f")
    signe = "\u2212" if nombre < 0 else ""
    return signe + entier + ("," + decimale if decimale else "")


# Limite physique de l'eau (pression de vapeur), à affiner selon l'altitude du projet en session calculs.
SEUIL_PRESSION_VAPEUR_M = -10.0

NOTE_DEPRESSION = (
    "Dépression : la demande n'est pas servie en ce nœud ; "
    "risque d'intrusion par les joints et les fuites."
)
NOTE_DEMANDE_NON_SATISFAITE = (
    "Pression impossible en réalité (sous la pression de vapeur de l'eau) : "
    "le calcul impose la demande, alors que le réseau ne peut pas la fournir dans ce scénario."
)


def libelle_pression_negative(valeur: Any) -> str:
    """Qualifie une pression négative : dépression ou demande non satisfaite."""
    try:
        pression = float(valeur)
    except (TypeError, ValueError):
        return ""
    if pression < SEUIL_PRESSION_VAPEUR_M:
        return "demande non satisfaite"
    if pression < 0:
        return f"dépression {formater_nombre(pression)} m"
    return ""


def notes_pression_negatives(pressions: Any) -> list[str]:
    """Notes des niveaux réellement présents, dépression puis demande non satisfaite."""
    presentes = set()
    for valeur in pressions or []:
        try:
            pression = float(valeur)
        except (TypeError, ValueError):
            continue
        if pression < SEUIL_PRESSION_VAPEUR_M:
            presentes.add(NOTE_DEMANDE_NON_SATISFAITE)
        elif pression < 0:
            presentes.add(NOTE_DEPRESSION)
    return [note for note in (NOTE_DEPRESSION, NOTE_DEMANDE_NON_SATISFAITE) if note in presentes]

# Libellés de scénarios en casse de phrase (jamais de majuscules de titre).
_SCENARIOS_AFFICHAGE = {
    "NORMAL": "normal",
    "JOUR": "jour",
    "NUIT": "nuit",
    "POINTE": "pointe",
    "CREUSE": "heures creuses",
    "FUTUR": "futur",
    "ETE": "été",
    "HIVER": "hiver",
    "INCENDIE": "incendie",
    "PANNE_POMPE": "panne pompe",
    "FUTUR_10ANS": "futur 10 ans",
    "SECHERESSE": "sécheresse",
    "BASE": "base",
    "ENSEMBLE": "ensemble",
}


def formater_scenario(valeur: Any) -> str:
    """Nom de scénario lisible en casse de phrase (« normal », « source wNode_7 seule »)."""
    texte = str(valeur or "").strip()
    if not texte:
        return ""
    if texte.lower().startswith("source_only:"):
        source = texte.split(":", 1)[1].strip()
        return f"source {source} seule" if source else "source seule"
    cle = texte.upper()
    if cle in _SCENARIOS_AFFICHAGE:
        return _SCENARIOS_AFFICHAGE[cle]
    if texte.isupper():
        return texte.lower().replace("_", " ")
    return texte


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
    fig._profil_figure = profile
    gs = GridSpec(nrows=len(ratios), ncols=1, height_ratios=ratios)
    gs.update(wspace=0.0, hspace=0.05, left=0.05, right=0.95, top=0.95, bottom=0.05)

    axes = {"fig": fig}
    current_row = 0

    if show_header:
        ax_head = fig.add_subplot(gs[current_row])
        ax_head.axis("off")
        ax_head._role_figure = "header"
        axes["header"] = ax_head
        current_row += 1

    ax_map = fig.add_subplot(gs[current_row])
    ax_map._role_figure = "map"
    axes["map"] = ax_map
    current_row += 1

    if show_legend:
        ax_leg = fig.add_subplot(gs[current_row])
        ax_leg.axis("off")
        ax_leg._role_figure = "legend"
        axes["legend"] = ax_leg
        current_row += 1

    if show_footer:
        ax_foot = fig.add_subplot(gs[current_row])
        ax_foot.axis("off")
        ax_foot._role_figure = "footer"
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
    fig._profil_figure = profile
    # On crée une grille avec N lignes (selon ratios) et 2 colonnes
    gs = GridSpec(nrows=len(ratios), ncols=2, height_ratios=ratios)
    gs.update(wspace=0.15, hspace=0.1, left=0.05, right=0.95, top=0.95, bottom=0.05)

    axes = {"fig": fig}
    current_row = 0

    if show_header:
        # L'en-tête occupe les deux colonnes
        ax_head = fig.add_subplot(gs[current_row, :])
        ax_head.axis("off")
        ax_head._role_figure = "header"
        axes["header"] = ax_head
        current_row += 1

    # Zones de dessin principales (côte-à-côte)
    ax_left = fig.add_subplot(gs[current_row, 0])
    ax_right = fig.add_subplot(gs[current_row, 1])
    ax_left._role_figure = "map"
    ax_right._role_figure = "graph"
    axes["map"] = ax_left
    axes["graph"] = ax_right
    current_row += 1

    if show_legend:
        # La légende occupe les deux colonnes
        ax_leg = fig.add_subplot(gs[current_row, :])
        ax_leg.axis("off")
        ax_leg._role_figure = "legend"
        axes["legend"] = ax_leg
        current_row += 1

    if show_footer:
        # Le pied de page occupe les deux colonnes
        ax_foot = fig.add_subplot(gs[current_row, :])
        ax_foot.axis("off")
        ax_foot._role_figure = "footer"
        axes["footer"] = ax_foot
        current_row += 1

    return axes


def create_standard_figure(has_legend: bool = True) -> Tuple[plt.Figure, plt.Axes, Optional[plt.Axes]]:
    """
    [DÉPRÉCIÉ] Utilisez create_flexible_figure pour les nouveaux développements.
    Gabarit standard 15x10 avec zone dessin 6/8 et zone légende 2/8 si besoin.
    """
    fig = plt.figure(figsize=(15, 10))
    fig._profil_figure = "STANDARD"
    if has_legend:
        gs = fig.add_gridspec(1, 2, width_ratios=[6, 2], wspace=0.03)
        ax = fig.add_subplot(gs[0, 0])
        ax._role_figure = "map"
        ax_leg = fig.add_subplot(gs[0, 1])
        ax_leg.axis("off")
        ax_leg._role_figure = "legend"
        return fig, ax, ax_leg
    ax = fig.add_subplot(1, 1, 1)
    ax._role_figure = "map"
    return fig, ax, None


def apply_standard_layout(fig: plt.Figure) -> None:
    fig.subplots_adjust(left=0.04, right=0.98, bottom=0.08, top=0.94, wspace=0.02)


def create_dual_figure() -> Tuple[plt.Figure, plt.Axes, plt.Axes]:
    """
    Gabarit 15x10.5 pour deux graphes de même taille.
    """
    fig = plt.figure(figsize=(15, 10.5))
    fig._profil_figure = "STANDARD"
    gs = fig.add_gridspec(1, 2, width_ratios=[1, 1], wspace=0.08)
    ax_left = fig.add_subplot(gs[0, 0])
    ax_right = fig.add_subplot(gs[0, 1])
    ax_left._role_figure = "map"
    ax_right._role_figure = "graph"
    return fig, ax_left, ax_right


def apply_dual_layout(fig: plt.Figure) -> None:
    fig.subplots_adjust(left=0.04, right=0.98, bottom=0.07, top=0.95, wspace=0.08)


def tighten_axes(ax: plt.Axes, x_pad: float = 0.02, y_pad: float = 0.04) -> None:
    ax.margins(x=x_pad, y=y_pad)


def formater_coordonnees_plan(ax: plt.Axes) -> None:
    """Affiche les coordonnées du plan en entier (jamais la notation « 1e6 »)."""
    formateur = FuncFormatter(lambda valeur, position: f"{int(round(valeur))}")
    ax.xaxis.set_major_formatter(formateur)
    ax.yaxis.set_major_formatter(formateur)


def unite_plan(coordonnees, liens, segments) -> str:
    """Unité du plan : « m » si le rapport médian longueur de conduite / distance ≈ 1.

    Même règle et même médiane que HPPlanOutils.unite (static/js/hp-plan-outils.js) :
    le rapport médian doit être strictement entre 0,9 et 1,1 ; pour un nombre pair de
    rapports, la médiane haute (indice n // 2) est retenue. Sinon, chaîne vide.
    """
    co = dict(coordonnees or {})
    par_id = {str(lien.get("id")): lien for lien in (liens or [])}
    rapports = []
    for segment in segments or []:
        lien = par_id.get(str(segment.get("pipe_id")))
        if not lien:
            continue
        a = co.get(str(lien.get("from")))
        b = co.get(str(lien.get("to")))
        if not a or not b:
            continue
        try:
            ax, ay = (float(a["x"]), float(a["y"])) if isinstance(a, dict) else (float(a[0]), float(a[1]))
            bx, by = (float(b["x"]), float(b["y"])) if isinstance(b, dict) else (float(b[0]), float(b[1]))
            distance = ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5
            longueur = float(segment.get("length_m"))
        except (TypeError, ValueError, KeyError, IndexError):
            continue
        if distance > 0 and longueur > 0:
            rapports.append(longueur / distance)
    if not rapports:
        return ""
    rapports.sort()
    mediane = rapports[len(rapports) // 2]
    return "m" if 0.9 < mediane < 1.1 else ""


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


# --- HABILLAGE CENTRALISÉ ET SIGNATURE EN PIED ---

def _trouver_axe_role(fig: plt.Figure, role: str) -> Optional[plt.Axes]:
    for axe in getattr(fig, "axes", []) or []:
        if getattr(axe, "_role_figure", None) == role:
            return axe
    return None


def appliquer_theme_figure(fig: plt.Figure) -> None:
    """Applique la police et le fond uniques à une figure existante."""
    fig.patch.set_facecolor(THEME_FIGURE["couleur_fond"])
    for artiste in fig.findobj(Text):
        try:
            artiste.set_fontfamily(THEME_FIGURE["police"])
        except Exception:
            pass


def mettre_titre_figure(fig: plt.Figure, titre: str, axe_entete: Optional[plt.Axes] = None) -> Optional[Text]:
    """Écrit le titre dans la bande d'en-tête, ou au-dessus de la figure s'il n'y en a pas."""
    if not titre:
        return None
    entete = axe_entete if getattr(axe_entete, "_role_figure", None) == "header" else _trouver_axe_role(fig, "header")
    if entete is not None:
        texte = entete.text(
            0.5, 0.5, titre,
            ha="center", va="center",
            fontsize=THEME_FIGURE["taille_titre"],
            fontweight="bold",
            color=THEME_FIGURE["couleur_texte"],
            transform=entete.transAxes,
        )
    else:
        texte = fig.suptitle(
            titre,
            x=0.5, y=0.985, va="top",
            fontsize=THEME_FIGURE["taille_titre"],
            fontweight="bold",
            color=THEME_FIGURE["couleur_texte"],
        )
        texte._element_tag = "title"
        return texte
    texte._element_tag = "header"
    return texte


def ajouter_signature_pied(
    fig: plt.Figure,
    axe_pied: Optional[plt.Axes] = None,
    *,
    taille: Optional[float] = None,
    couleur: Optional[str] = None,
    decalage: float = 0.0,
) -> Text:
    """Pose la signature unique dans le pied (axe de pied dédié ou bande basse de la figure)."""
    from core.branding import signature_figure

    existante = getattr(fig, "_signature_figure_texte", None)
    if existante is not None:
        return existante
    pied = axe_pied if getattr(axe_pied, "_role_figure", None) == "footer" else _trouver_axe_role(fig, "footer")
    texte_signature = signature_figure()
    taille = taille or THEME_FIGURE["taille_signature"]
    couleur = couleur or THEME_FIGURE["couleur_signature"]
    if pied is not None:
        texte = pied.text(
            0.99, 0.5, texte_signature,
            ha="right", va="center",
            transform=pied.transAxes,
            fontsize=taille,
            color=couleur,
            fontweight="normal",
        )
    else:
        texte = fig.text(
            0.992,
            float(THEME_FIGURE["marge_pied_figure"]) + float(decalage or 0.0),
            texte_signature,
            ha="right", va="bottom",
            fontsize=taille,
            color=couleur,
            fontweight="normal",
        )
    texte._element_tag = "branding"
    fig._signature_figure_texte = texte
    return texte


def ajouter_note_pied(
    fig: plt.Figure,
    note: Optional[str],
    axe_pied: Optional[plt.Axes] = None,
    *,
    taille: Optional[float] = None,
    couleur: Optional[str] = None,
    alignement: str = "left",
) -> Optional[Text]:
    """Écrit une note de pied (scénario, date, conformité) à gauche du pied."""
    if not note:
        return None
    pied = axe_pied if getattr(axe_pied, "_role_figure", None) == "footer" else _trouver_axe_role(fig, "footer")
    taille = taille or THEME_FIGURE["taille_note"]
    couleur = couleur or THEME_FIGURE["couleur_texte_secondaire"]
    if pied is not None:
        texte = pied.text(
            0.01 if alignement == "left" else 0.5,
            0.5,
            note,
            ha=alignement,
            va="center",
            transform=pied.transAxes,
            fontsize=taille,
            color=couleur,
        )
    else:
        texte = fig.text(
            0.008 if alignement == "left" else 0.5,
            THEME_FIGURE["marge_pied_figure"],
            note,
            ha=alignement,
            va="bottom",
            fontsize=taille,
            color=couleur,
        )
    texte._element_tag = "footer"
    return texte


def habiller_figure(
    fig: plt.Figure,
    titre: Optional[str] = None,
    *,
    note_pied: Optional[str] = None,
    signature: bool = True,
    profil: Optional[str] = None,
) -> plt.Figure:
    """
    Point unique d'habillage d'une figure : thème, titre, note et signature en pied.
    Le titre est masqué pour les profils ARTICLE et MINIMAL ; la signature est masquée
    pour le profil MINIMAL. La signature n'est jamais posée sur la zone de dessin.
    """
    profil_effectif = profil or getattr(fig, "_profil_figure", None) or "STANDARD"
    appliquer_theme_figure(fig)
    if titre and profil_effectif not in ("ARTICLE", "MINIMAL"):
        mettre_titre_figure(fig, titre)
    if signature and profil_effectif != "MINIMAL":
        ajouter_signature_pied(fig)
    if note_pied and profil_effectif in ("STANDARD", "THESE"):
        ajouter_note_pied(fig, note_pied)
    return fig


def sauvegarder_figure(fig: plt.Figure, chemin: str | Path, dpi: int = 300, **kwargs) -> Path:
    """Enregistre la figure avec les réglages de sortie uniques (fond blanc, cadrage serré)."""
    out = Path(chemin)
    out.parent.mkdir(parents=True, exist_ok=True)
    options = {
        "dpi": dpi,
        "bbox_inches": "tight",
        "facecolor": THEME_FIGURE["couleur_fond"],
    }
    options.update(kwargs)
    fig.savefig(out, **options)
    return out


configurer_style_figure()
