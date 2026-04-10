"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Génération de graphiques de profils de pertes de charge (PDC).
"""

from __future__ import annotations
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib as mpl

from core.branding import add_branding_header
from core.plot_layout import apply_standard_layout, create_flexible_figure
from core.pressure_loss_utils import (
    load_profiles_from_csv,
    load_profiles_from_branch_data,
    _build_segment_annotations,
    export_profiles_csv
)

mpl.rcParams.update({
    'font.family': 'DejaVu Sans', 'axes.titleweight': 'bold', 'axes.linewidth': 1.2,
    'grid.alpha': 0.3, 'grid.linewidth': 0.5
})

FIGSIZE_WIDE, FIGSIZE_STD = (16, 9), (14, 8)
TITLE_FONTSIZE, LABEL_FONTSIZE, TICK_FONTSIZE, LEGEND_FONTSIZE, ANNOTATION_FONTSIZE = 14, 11, 9, 8, 7.5
PROFILE_COLORS = ["#1e40af", "#dc2626", "#059669", "#d97706", "#7c3aed", "#0891b2", "#be185d", "#65a30d"]
LINE_STYLES = ['-', '--', '-.', ':']

def plot_pressure_loss_profiles(profiles_data: Dict[str, Any], source_id: Optional[str] = None, output_path: Optional[str] | Optional[Path] = None, title: Optional[str] = None, max_profiles: int = 5, show_pressure: bool = True, show_segments: bool = True, show_branding: bool = True, figsize: Tuple[float, float] = FIGSIZE_WIDE, dpi: int = 300) -> Optional[Path]:
    """Trace les profils de pertes de charge cumulées pour une source donnée."""
    sources = profiles_data.get("sources", {})
    if not sources: return None
    source_id = source_id or sorted(sources.keys())[0]
    profiles_to_plot = sources.get(source_id, [])[:max_profiles]
    if not profiles_to_plot: return None

    axes_dict = create_flexible_figure(profile="STANDARD", figsize=figsize, dpi=dpi)
    fig, ax_pdc = axes_dict["fig"], axes_dict["map"]
    ax_leg, ax_head, ax_foot = axes_dict.get("legend"), axes_dict.get("header"), axes_dict.get("footer")
    ax_pressure = ax_pdc.twinx() if show_pressure else None

    for idx, profile in enumerate(profiles_to_plot):
        rows = profile["rows"]
        if len(rows) < 2: continue
        distances, chutes, pressures = [r["distance_km"] for r in rows], [r["chute_pression_m"] for r in rows], [r["pression_m"] for r in rows]
        color, cible, max_chute, longueur = PROFILE_COLORS[idx % len(PROFILE_COLORS)], profile["cible"], profile["max_chute"], profile["longueur_km"]
        taux = (max_chute / longueur) if longueur > 0 else 0.0
        
        ax_pdc.plot(distances, chutes, color=color, linewidth=2.5, linestyle='-', marker='o', markersize=5, markerfacecolor=color, markeredgecolor='white', markeredgewidth=1.2, label=f"{source_id} → {cible} (ΔH={max_chute:.1f}m, {taux:.1f}m/km)", zorder=5)
        ax_pdc.fill_between(distances, chutes, alpha=0.06, color=color, zorder=1)
        if ax_pressure: ax_pressure.plot(distances, pressures, color=color, linewidth=1.2, linestyle='--', alpha=0.5, zorder=3)

        if show_segments:
            significant_segs = [(dp, dl, sl) for dp, dl, sl in _build_segment_annotations(rows) if abs(dp) >= 2.0][:6]
            for sidx, (dist_mid, delta_pdc, seg_label) in enumerate(significant_segs):
                idx_m = next((i for i in range(len(distances)-1) if distances[i] <= dist_mid <= distances[i+1]), None)
                y_p = (chutes[idx_m] + chutes[idx_m+1])/2.0 if idx_m is not None else max(chutes)*0.5
                ax_pdc.annotate(f"ΔPDC={abs(delta_pdc):.1f}m", xy=(dist_mid, y_p), xytext=(8, [12, -14][sidx%2]), textcoords="offset points", fontsize=ANNOTATION_FONTSIZE, color=color, alpha=0.75, ha='left', va='center', arrowprops=dict(arrowstyle='-', color=color, alpha=0.3, lw=0.6))
        ax_pdc.scatter([distances[-1]], [chutes[-1]], s=100, marker='*', color=color, edgecolors='white', linewidths=1.0, zorder=8)

    ax_pdc.set_xlabel('Distance depuis la source (km)', fontsize=LABEL_FONTSIZE)
    ax_pdc.set_ylabel('Chute de pression cumulée - PDC (m)', fontsize=LABEL_FONTSIZE, color='#1e40af')
    ax_pdc.tick_params(axis='both', labelsize=TICK_FONTSIZE)
    ax_pdc.tick_params(axis='y', labelcolor='#1e40af')
    ax_pdc.grid(True, alpha=0.3, linestyle='-', linewidth=0.5)
    if ax_pressure:
        ax_pressure.set_ylabel('Pression au nœud (m)', fontsize=LABEL_FONTSIZE, color='#6b7280')
        ax_pressure.tick_params(axis='y', labelcolor='#6b7280', labelsize=TICK_FONTSIZE)

    fig_title = title or f"PRESSURE LOSS PROFILES - {source_id.upper()}"
    if ax_head: ax_head.text(0.5, 0.5, fig_title.upper(), ha='center', va='center', fontsize=12, fontweight='bold', transform=ax_head.transAxes)
    else: ax_pdc.set_title(fig_title, fontsize=TITLE_FONTSIZE, fontweight='bold', pad=12)

    handles, labels = ax_pdc.get_legend_handles_labels()
    if ax_leg:
        ax_leg.axis("off")
        ax_leg.legend(handles, labels, loc='center', ncol=max(1, (len(labels)+1)//2), fontsize=LEGEND_FONTSIZE, framealpha=0.95, edgecolor='#cccccc')
    else: ax_pdc.legend(handles, labels, loc='upper right', fontsize=LEGEND_FONTSIZE)

    if show_branding:
        add_branding_header(fig, ax=ax_foot if ax_foot else ax_pdc)

    apply_standard_layout(fig)
    if output_path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out, dpi=dpi, bbox_inches='tight')
        plt.close(fig); return out
    plt.close(fig); return None

def plot_all_sources_comparison(profiles_data: Dict[str, Any], output_path: Optional[str] | Optional[Path] = None, title: Optional[str] = None, max_profiles_per_source: int = 3, show_branding: bool = True, figsize: Tuple[float, float] = (16, 12), dpi: int = 300) -> Optional[Path]:
    """Trace une figure comparative avec un sous-graphe par source."""
    sources = profiles_data.get("sources", {})
    if not sources: return None
    s_ids = sorted(sources.keys())
    ncols = min(2, len(s_ids))
    nrows = math.ceil(len(s_ids) / ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(figsize[0], figsize[1] * nrows / 2), squeeze=False)

    for sidx, sid in enumerate(s_ids):
        ax = axes[sidx // ncols][sidx % ncols]
        for pidx, profile in enumerate(sources[sid][:max_profiles_per_source]):
            rows = profile["rows"]
            if len(rows) < 2: continue
            distances, chutes, color = [r["distance_km"] for r in rows], [r["chute_pression_m"] for r in rows], PROFILE_COLORS[pidx % len(PROFILE_COLORS)]
            taux = (profile["max_chute"] / profile["longueur_km"]) if profile["longueur_km"] > 0 else 0.0
            ax.plot(distances, chutes, color=color, linewidth=2.0, marker='o', markersize=4, markerfacecolor=color, markeredgecolor='white', markeredgewidth=0.8, label=f"→ {profile['cible']} (ΔH={profile['max_chute']:.1f}m, {taux:.1f}m/km)", zorder=5)
            ax.fill_between(distances, chutes, alpha=0.05, color=color)
            ax.scatter([distances[-1]], [chutes[-1]], s=80, marker='*', color=color, edgecolors='white', linewidths=0.8, zorder=8)
        ax.set_xlabel('Distance (km)', fontsize=LABEL_FONTSIZE - 1)
        ax.set_ylabel('PDC cumulée (m)', fontsize=LABEL_FONTSIZE - 1)
        ax.set_title(f'Source: {sid}', fontsize=SUBTITLE_FONTSIZE, fontweight='bold')
        ax.grid(True, alpha=0.3); ax.tick_params(labelsize=TICK_FONTSIZE)
        ax.legend(fontsize=LEGEND_FONTSIZE - 1, loc='upper left', framealpha=0.9)

    for i in range(len(s_ids), nrows * ncols): axes[i // ncols][i % ncols].set_visible(False)
    fig_title = title or "Profils de Pertes de Charge - Toutes les Sources"
    fig.suptitle(fig_title, fontsize=TITLE_FONTSIZE, fontweight='bold', y=1.01)
    fig.tight_layout()
    if show_branding: add_branding_header(fig, axes[0][0])
    if output_path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out, dpi=dpi, bbox_inches='tight')
        plt.close(fig); return out
    plt.close(fig); return None

def generate_all_pressure_loss_profiles(project_path: str | Path, output_dir: Optional[str | Path] = None, max_profiles: int = 5, show_pressure: bool = True, show_segments: bool = True, dpi: int = 300) -> List[Path]:
    """Génère tous les graphiques de profils PDC pour un projet."""
    p_path = Path(project_path)
    o_dir = Path(output_dir) if output_dir else p_path / "outputs" / "courbes" / "pression_vitesse"
    o_dir.mkdir(parents=True, exist_ok=True)
    csv_dir = p_path / "outputs" / "courbes" / "pression_vitesse"
    generated_files = []

    for pattern in ["profils_chute_pression_ensemble.csv", "profils_chute_pression_source_*.csv", "profils_chute_pression.csv"]:
        for csv_f in sorted(csv_dir.glob(pattern)):
            try: data = load_profiles_from_csv(csv_f)
            except: continue
            if data["profile_count"] == 0: continue
            for sid in data["sources"]:
                safe_s = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in sid)
                res = plot_pressure_loss_profiles(data, source_id=sid, output_path=o_dir / f"profil_pdc_{csv_f.stem}_{safe_s}.png", max_profiles=max_profiles, show_pressure=show_pressure, show_segments=show_segments, dpi=dpi)
                if res: generated_files.append(res)
                csv_res = export_profiles_csv(data, source_id=sid, output_path=o_dir / f"profil_pdc_{csv_f.stem}_{safe_s}.csv", max_profiles=max_profiles)
                if csv_res: generated_files.append(csv_res)
    return generated_files
