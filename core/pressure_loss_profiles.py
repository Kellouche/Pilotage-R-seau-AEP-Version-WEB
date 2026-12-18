"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-18
Objet : Génération des profils de pertes de charge (PDC) le long des branches critiques.
        La lecture et l'export CSV sont assurés par core/pressure_loss_utils.py (réexportés ici).

Ce module trace les profils de chute de pression cumulée depuis la source
jusqu'au terminal pour chaque branche critique, permettant de visualiser
la distribution spatiale des pertes de charge dans le réseau.

Usage:
    from core.pressure_loss_profiles import (
        load_profiles_from_csv,
        load_profiles_from_branch_data,
        plot_pressure_loss_profiles,
        generate_all_pressure_loss_profiles,
    )
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use('Agg')

import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

from core.plot_layout import create_flexible_figure, formater_nombre, habiller_figure, sauvegarder_figure
from core.pressure_loss_utils import (
    _build_segment_annotations,
    export_profiles_csv,
    load_profiles_from_branch_data,
    load_profiles_from_csv,
)

__all__ = [
    "load_profiles_from_csv",
    "load_profiles_from_branch_data",
    "export_profiles_csv",
    "plot_pressure_loss_profiles",
    "plot_all_sources_comparison",
    "generate_all_pressure_loss_profiles",
]

# Taille des figures
FIGSIZE_WIDE = (16, 9)
FIGSIZE_STD = (14, 8)

# Polices
TITLE_FONTSIZE = 14
SUBTITLE_FONTSIZE = 11
LABEL_FONTSIZE = 11
TICK_FONTSIZE = 9
LEGEND_FONTSIZE = 8
ANNOTATION_FONTSIZE = 7.5

# En dessous de cette variation (m), l'axe de pression n'apporterait aucune information.
TOLERANCE_AXE_PRESSION_M = 0.1

# Couleurs pour les profils (palette technique professionnelle)
PROFILE_COLORS = [
    "#1e40af",  # Bleu foncé
    "#dc2626",  # Rouge
    "#059669",  # Vert
    "#d97706",  # Orange
    "#7c3aed",  # Violet
    "#0891b2",  # Cyan
    "#be185d",  # Rose
    "#65a30d",  # Lime
]

# Style des lignes de profil
LINE_STYLES = ['-', '--', '-.', ':']


def plot_pressure_loss_profiles(
    profiles_data: Dict[str, Any],
    source_id: Optional[str] = None,
    output_path: Optional[str] | Optional[Path] = None,
    title: Optional[str] = None,
    max_profiles: int = 5,
    show_pressure: bool = True,
    show_segments: bool = True,
    show_branding: bool = True,
    figsize: Tuple[float, float] = FIGSIZE_WIDE,
    dpi: int = 300,
) -> Optional[Path]:
    """
    Trace les profils de pertes de charge pour une source donnée.

    Crée un graphique avec:
    - Courbes de chute de pression cumulée (axe Y principal) pour chaque terminal
    - Courbes de pression (axe Y secondaire, optionnel) en pointillés fins
    - Annotations des segments de conduite (optionnel)

    Args:
        profiles_data: Données chargées via load_profiles_from_csv() ou load_profiles_from_branch_data()
        source_id: ID de la source à tracer (si None, utilise la première source disponible)
        output_path: Chemin de sortie pour l'image PNG
        title: Titre personnalisé
        max_profiles: Nombre max de profils par source
        show_pressure: Afficher aussi les pressions (axe secondaire)
        show_segments: Annoter les segments de conduite
        show_branding: Ajouter le branding HydroPilot
        figsize: Taille de la figure
        dpi: Résolution de sortie

    Returns:
        Chemin du fichier généré ou None
    """
    sources = profiles_data.get("sources", {})
    if not sources:
        return None

    if source_id is None:
        source_id = sorted(sources.keys())[0]

    source_profiles = sources.get(source_id, [])
    if not source_profiles:
        return None

    # Limiter le nombre de profils
    profiles_to_plot = source_profiles[:max_profiles]
    n_profiles = len(profiles_to_plot)

    if n_profiles == 0:
        return None

    # Créer le layout flexible
    axes_dict = create_flexible_figure(profile="STANDARD", figsize=figsize, dpi=dpi)
    fig = axes_dict["fig"]
    ax_pdc = axes_dict["map"]
    ax_leg = axes_dict.get("legend")
    # Dégager le titre de l'axe des distances : la légende occupe la rangée du dessous
    ax_pdc.get_subplotspec().get_gridspec().update(hspace=0.38)

    # Axe secondaire pour la pression, seulement si la pression varie vraiment
    pressions_toutes = [
        float(r["pression_m"])
        for profil in profiles_to_plot
        for r in profil["rows"]
        if r.get("pression_m") is not None
    ]
    variation_pression = (max(pressions_toutes) - min(pressions_toutes)) if pressions_toutes else 0.0
    ax_pressure = None
    if show_pressure and variation_pression >= TOLERANCE_AXE_PRESSION_M:
        ax_pressure = ax_pdc.twinx()

    scenario_name = profiles_data.get("scenario", "")

    for idx, profile in enumerate(profiles_to_plot):
        rows = profile["rows"]
        if len(rows) < 2:
            continue

        distances = [r["distance_km"] for r in rows]
        chutes = [r["chute_pression_m"] for r in rows]
        pressures = [r["pression_m"] for r in rows]
        cible = profile["cible"]
        max_chute = profile["max_chute"]
        longueur = profile["longueur_km"]
        taux = (max_chute / longueur) if longueur > 0 else 0.0

        color = PROFILE_COLORS[idx % len(PROFILE_COLORS)]

        # Courbe de chute de pression cumulée (PDC)
        label_pdc = f"{source_id} → {cible} (ΔH = {formater_nombre(max_chute)} m, {formater_nombre(taux)} m/km)"
        ax_pdc.plot(
            distances, chutes,
            color=color,
            linewidth=2.5,
            linestyle='-',
            marker='o',
            markersize=5,
            markerfacecolor=color,
            markeredgecolor='white',
            markeredgewidth=1.2,
            label=label_pdc,
            zorder=5,
        )

        # Remplissage sous la courbe pour visualiser les pertes
        ax_pdc.fill_between(
            distances, chutes,
            alpha=0.06,
            color=color,
            zorder=1,
        )

        # Courbe de pression (axe secondaire)
        if ax_pressure is not None:
            ax_pressure.plot(
                distances, pressures,
                color=color,
                linewidth=1.2,
                linestyle='--',
                alpha=0.5,
                zorder=3,
            )

        # Annotations des segments significatifs uniquement (ΔPDC > 2m)
        if show_segments and len(rows) > 1:
            seg_annotations = _build_segment_annotations(rows)
            # Filtrer : ne garder que les segments avec ΔPDC significatif
            min_delta_for_label = 2.0
            significant_segs = [
                (dp, dl, sl) for dp, dl, sl in seg_annotations
                if abs(dp) >= min_delta_for_label
            ]
            # Limiter à 6 annotations max par profil pour éviter l'encombrement
            significant_segs = significant_segs[:6]
            # Décalage vertical alterné pour éviter la superposition
            y_offsets = [12, -14, 12, -14, 12, -14]
            for sidx, (dist_mid, delta_pdc, seg_label) in enumerate(significant_segs):
                # Position Y sur la courbe
                idx_mid = None
                for i in range(len(distances) - 1):
                    if distances[i] <= dist_mid <= distances[i + 1]:
                        idx_mid = i
                        break
                if idx_mid is not None:
                    y_pos = (chutes[idx_mid] + chutes[idx_mid + 1]) / 2.0
                else:
                    y_pos = max(chutes) * 0.5

                y_off = y_offsets[sidx % len(y_offsets)]
                ax_pdc.annotate(
                    f"ΔPDC = {formater_nombre(abs(delta_pdc))} m",
                    xy=(dist_mid, y_pos),
                    xytext=(8, y_off),
                    textcoords="offset points",
                    fontsize=ANNOTATION_FONTSIZE,
                    color=color,
                    alpha=0.75,
                    ha='left',
                    va='center',
                    fontweight='normal',
                    arrowprops=dict(
                        arrowstyle='-',
                        color=color,
                        alpha=0.3,
                        lw=0.6,
                    ),
                )

        # Marquer le point terminal avec une étoile
        ax_pdc.scatter(
            [distances[-1]], [chutes[-1]],
            s=100,
            marker='*',
            color=color,
            edgecolors='white',
            linewidths=1.0,
            zorder=8,
        )

    # Pression négative : visible avec sa valeur, jamais masquée
    if pressions_toutes and min(pressions_toutes) < 0:
        ax_pdc.text(
            0.01, 0.02,
            "Pression négative : cette source seule ne peut pas servir la demande",
            transform=ax_pdc.transAxes, ha='left', va='bottom', fontsize=9, color='#b91c1c',
            bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor='#fca5a5', alpha=0.95),
            zorder=12,
        )

    # Configuration de l'axe principal (PDC)
    ax_pdc.set_xlabel('Distance depuis la source (km)', fontsize=LABEL_FONTSIZE)
    ax_pdc.set_ylabel('Chute de pression cumulée - PDC (m)', fontsize=LABEL_FONTSIZE, color='#1e40af')
    ax_pdc.tick_params(axis='both', labelsize=TICK_FONTSIZE)
    ax_pdc.tick_params(axis='y', labelcolor='#1e40af')
    ax_pdc.grid(True, alpha=0.3, linestyle='-', linewidth=0.5)



    # Configuration de l'axe secondaire (Pression)
    if ax_pressure is not None:
        ax_pressure.set_ylabel('Pression au nœud (m)', fontsize=LABEL_FONTSIZE, color='#6b7280')
        ax_pressure.yaxis.set_major_formatter(
            FuncFormatter(lambda v, pos: f"{v:.1f}".replace(".", ",").replace("-", "\u2212"))
        )
        ax_pressure.tick_params(axis='y', labelcolor='#6b7280', labelsize=TICK_FONTSIZE)

    # Titre
    if title:
        fig_title = title
    else:
        fig_title = f"Profils de perte de charge - {source_id}"
        if scenario_name and scenario_name != "unknown":
            fig_title += f" | {scenario_name}"

    if ax_leg:
        ax_leg.axis("off")
        handles_pdc, labels_pdc = ax_pdc.get_legend_handles_labels()
        ax_leg.legend(
            handles_pdc, labels_pdc,
            loc='center',
            ncol=max(1, (len(labels_pdc)+1)//2),
            fontsize=LEGEND_FONTSIZE,
            framealpha=0.95,
            edgecolor='#cccccc',
        )
    else:
        handles_pdc, labels_pdc = ax_pdc.get_legend_handles_labels()
        if handles_pdc:
            ax_pdc.legend(handles_pdc, labels_pdc, loc='upper right', fontsize=LEGEND_FONTSIZE)

    habiller_figure(fig, fig_title, signature=show_branding)

    # Sauvegarder
    if output_path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        sauvegarder_figure(fig, out, dpi=dpi)
        plt.close(fig)
        return out

    plt.close(fig)
    return None


def plot_all_sources_comparison(
    profiles_data: Dict[str, Any],
    output_path: Optional[str] | Optional[Path] = None,
    title: Optional[str] = None,
    max_profiles_per_source: int = 3,
    show_branding: bool = True,
    figsize: Tuple[float, float] = (16, 12),
    dpi: int = 300,
) -> Optional[Path]:
    """
    Trace une figure comparative avec un sous-graphe par source.

    Args:
        profiles_data: Données chargées via load_profiles_from_*()
        output_path: Chemin de sortie
        title: Titre général
        max_profiles_per_source: Nombre max de profils par source
        show_branding: Ajouter le branding
        figsize: Taille de la figure
        dpi: Résolution

    Returns:
        Chemin du fichier généré
    """
    sources = profiles_data.get("sources", {})
    if not sources:
        return None

    source_ids = sorted(sources.keys())
    n_sources = len(source_ids)

    if n_sources == 0:
        return None

    # Disposition en grille
    ncols = min(2, n_sources)
    nrows = math.ceil(n_sources / ncols)

    fig, axes = plt.subplots(
        nrows, ncols,
        figsize=(figsize[0], figsize[1] * nrows / 2),
        squeeze=False,
    )

    scenario_name = profiles_data.get("scenario", "")

    for sidx, source_id in enumerate(source_ids):
        row = sidx // ncols
        col = sidx % ncols
        ax = axes[row][col]

        source_profiles = sources[source_id][:max_profiles_per_source]

        for pidx, profile in enumerate(source_profiles):
            rows = profile["rows"]
            if len(rows) < 2:
                continue

            distances = [r["distance_km"] for r in rows]
            chutes = [r["chute_pression_m"] for r in rows]
            cible = profile["cible"]
            max_chute = profile["max_chute"]
            longueur = profile["longueur_km"]
            taux = (max_chute / longueur) if longueur > 0 else 0.0

            color = PROFILE_COLORS[pidx % len(PROFILE_COLORS)]

            ax.plot(
                distances, chutes,
                color=color,
                linewidth=2.0,
                marker='o',
                markersize=4,
                markerfacecolor=color,
                markeredgecolor='white',
                markeredgewidth=0.8,
                label=f"→ {cible} (ΔH = {formater_nombre(max_chute)} m, {formater_nombre(taux)} m/km)",
                zorder=5,
            )
            ax.fill_between(distances, chutes, alpha=0.05, color=color)

            # Étoile au terminal
            ax.scatter(
                [distances[-1]], [chutes[-1]],
                s=80, marker='*',
                color=color, edgecolors='white',
                linewidths=0.8, zorder=8,
            )

        # Configuration du sous-graphe
        ax.set_xlabel('Distance (km)', fontsize=LABEL_FONTSIZE - 1)
        ax.set_ylabel('PDC cumulée (m)', fontsize=LABEL_FONTSIZE - 1)
        ax.set_title(f'Source : {source_id}', fontsize=SUBTITLE_FONTSIZE, fontweight='bold')
        ax.grid(True, alpha=0.3)
        ax.tick_params(labelsize=TICK_FONTSIZE)
        ax.legend(fontsize=LEGEND_FONTSIZE - 1, loc='upper left', framealpha=0.9)

    # Masquer les axes vides
    for sidx in range(n_sources, nrows * ncols):
        row = sidx // ncols
        col = sidx % ncols
        axes[row][col].set_visible(False)

    fig_title = title or "Profils de perte de charge - toutes les sources"
    if not title and scenario_name and scenario_name != "unknown":
        fig_title += f" | Scénario : {scenario_name}"
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    habiller_figure(fig, fig_title, signature=show_branding)

    if output_path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        sauvegarder_figure(fig, out, dpi=dpi)
        plt.close(fig)
        return out

    plt.close(fig)
    return None


def generate_all_pressure_loss_profiles(
    project_path: str | Path,
    output_dir: Optional[str | Path] = None,
    max_profiles: int = 5,
    show_pressure: bool = True,
    show_segments: bool = True,
    dpi: int = 300,
) -> List[Path]:
    """
    Génère tous les graphiques de profils PDC pour un projet.

    Cherche les CSV de profils dans outputs/courbes/pression_vitesse/ et
    génère un graphique par source + un graphique comparatif.

    Args:
        project_path: Chemin du projet
        output_dir: Répertoire de sortie (défaut: outputs/courbes/pression_vitesse/)
        max_profiles: Nombre max de profils par source
        show_pressure: Afficher les pressions en axe secondaire
        show_segments: Annoter les segments
        dpi: Résolution

    Returns:
        Liste des fichiers PNG générés
    """
    project_path = Path(project_path)
    if output_dir is None:
        output_dir = project_path / "outputs" / "courbes" / "pression_vitesse"
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Chercher les CSV de profils
    csv_dir = project_path / "outputs" / "courbes" / "pression_vitesse"
    csv_patterns = [
        "profils_chute_pression_ensemble.csv",
        "profils_chute_pression_source_*.csv",
        "profils_chute_pression.csv",
    ]

    generated_files = []

    for pattern in csv_patterns:
        csv_files = sorted(csv_dir.glob(pattern))
        for csv_file in csv_files:
            try:
                profiles_data = load_profiles_from_csv(csv_file)
            except Exception as e:
                print(f"  Erreur lecture {csv_file.name}: {e}")
                continue

            if profiles_data["profile_count"] == 0:
                continue

            # Nom de base pour les sorties
            csv_stem = csv_file.stem

            # Générer un graphique par source
            for source_id in profiles_data["sources"]:
                safe_source = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in source_id)
                png_name = f"profil_pdc_{csv_stem}_{safe_source}.png"
                png_path = output_dir / png_name

                result = plot_pressure_loss_profiles(
                    profiles_data,
                    source_id=source_id,
                    output_path=png_path,
                    max_profiles=max_profiles,
                    show_pressure=show_pressure,
                    show_segments=show_segments,
                    dpi=dpi,
                )
                if result:
                    generated_files.append(result)
                    print(f"  Généré: {result.name}")

                # Export CSV des données du profil
                csv_name = f"profil_pdc_{csv_stem}_{safe_source}.csv"
                csv_path = output_dir / csv_name
                csv_result = export_profiles_csv(
                    profiles_data,
                    source_id=source_id,
                    output_path=csv_path,
                    max_profiles=max_profiles,
                )
                if csv_result:
                    generated_files.append(csv_result)
                    print(f"  Généré: {csv_result.name}")

    return generated_files
