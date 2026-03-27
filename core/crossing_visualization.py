"""
Temporal-Spatial Crossing Visualization Module.
Generates a chart combining pressure drop profiles and critical hours.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Any, Optional

from core.branding import add_branding_header
from core.plot_layout import create_standard_figure, apply_standard_layout, move_legend_to_axis

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False


def generate_temporal_spatial_crossing_chart(
    crossing_analysis: Dict[str, Any],
    output_path: str,
    title: str = "Temporal-Spatial Crossing: Pressure Profiles and Critical Hours",
) -> bool:
    """
    Génère un graphique de croisement temporel-spatial.
    
    Combine:
    - Profils de chute de pression (spatial)
    - Heures critiques (temporel)
    - Points de croisement identifiés
    
    Args:
        crossing_analysis: Résultat de cross_temporal_spatial_analysis
        output_path: Chemin de sortie pour le PNG
        title: Titre du graphique
    
    Returns:
        True si succès, False sinon
    """
    if not MATPLOTLIB_AVAILABLE:
        return False
    
    try:
        crossing_results = crossing_analysis.get("crossing_results", [])
        critical_hours_data = crossing_analysis.get("critical_hours_data", [])
        
        if not crossing_results:
            return False
        
        # Préparer les données
        hours = []
        delta_ps = []
        priorities = []
        segment_labels = []
        
        for result in crossing_results[:20]:  # Limiter à 20 points
            hour = result.get("hour", 0)
            delta_p = result.get("segment_delta_p", 0)
            priority = result.get("action_priority", "LOW")
            segment = result.get("segment_id", "N/A")
            
            hours.append(hour)
            delta_ps.append(delta_p)
            priorities.append(priority)
            segment_labels.append(segment)
        
        if not hours:
            return False
        
        # Créer le layout flexible
        from core.plot_layout import create_flexible_figure
        axes_dict = create_flexible_figure(profile="STANDARD", figsize=(14, 8))
        fig = axes_dict["fig"]
        ax = axes_dict["map"]
        ax_head = axes_dict.get("header")
        ax_foot = axes_dict.get("footer")
        ax_leg = axes_dict.get("legend")
        
        # Couleurs par priorité
        color_map = {
            "HIGH": "#dc2626",
            "MEDIUM": "#f59e0b",
            "LOW": "#3b82f6",
        }
        
        colors = [color_map.get(p, "#6b7280") for p in priorities]
        sizes = [120 if p == "HIGH" else 80 if p == "MEDIUM" else 50 for p in priorities]
        
        # Scatter plot principal
        scatter = ax.scatter(hours, delta_ps, c=colors, s=sizes, alpha=0.7, 
                            edgecolors='white', linewidth=2, zorder=5)
        
        # Ajouter labels sur points critiques (HIGH priority)
        for i, (h, dp, label, prio) in enumerate(zip(hours, delta_ps, segment_labels, priorities)):
            if prio == "HIGH" or i % max(1, len(hours) // 8) == 0:
                ax.annotate(f"{label}\n({dp:.1f}m)", 
                           xy=(h, dp), 
                           xytext=(10, 10), 
                           textcoords='offset points',
                           fontsize=8, 
                           ha='left',
                           bbox=dict(boxstyle='round,pad=0.4', 
                                    facecolor='white', 
                                    edgecolor=color_map.get(prio, "#6b7280"), 
                                    alpha=0.9),
                           arrowprops=dict(arrowstyle='->', 
                                         color=color_map.get(prio, "#6b7280"), 
                                         lw=1.5))
        
        # Zones d'heures critiques (fond coloré)
        if critical_hours_data:
            for ch in critical_hours_data[:10]:
                hour = ch.get("hour", 0)
                score = ch.get("total_score", 0)
                if score > 5:
                    ax.axvspan(hour - 0.5, hour + 0.5, alpha=0.15, color='#dc2626', zorder=1)
        
        # Ligne de seuil critique
        ax.axhline(y=5.0, color='#dc2626', linestyle='--', linewidth=2, 
                  alpha=0.5, label='Critical ΔP threshold (5m)', zorder=2)
        
        ax.set_xlabel('Hour (h)', fontsize=12, fontweight='bold')
        ax.set_ylabel('Pressure Drop ΔP (m)', fontsize=12, fontweight='bold')
        ax.set_title(title, fontsize=14, fontweight='bold', pad=20)
        ax.grid(True, alpha=0.3, linestyle='--', zorder=0)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        
        legend_elements = [
            mpatches.Patch(facecolor='#dc2626', alpha=0.7, label='PRIORITÉ HAUTE'),
            mpatches.Patch(facecolor='#f59e0b', alpha=0.7, label='PRIORITÉ MOYENNE'),
            mpatches.Patch(facecolor='#3b82f6', alpha=0.7, label='PRIORITÉ BASSE'),
            mpatches.Patch(facecolor='#dc2626', alpha=0.15, label='HEURES CRITIQUES'),
        ]
        
        if ax_leg:
            ax_leg.legend(handles=legend_elements, loc='center', ncol=4, fontsize=9, framealpha=0.95)
        else:
            ax.legend(handles=legend_elements, loc='upper right', fontsize=10, framealpha=0.95)
        
        # Gestion Titre
        if ax_head:
            ax_head.text(0.5, 0.5, title.upper(), ha='center', va='center', fontsize=13, fontweight='bold', transform=ax_head.transAxes)
        else:
            ax.set_title(title, fontsize=14, fontweight='bold', pad=20)

        # Gestion Branding
        if ax_foot:
            add_branding_header(fig, ax=ax_foot)
        else:
            add_branding_header(fig, ax)
        
        fig.savefig(output_path, dpi=300, facecolor='white', bbox_inches='tight')
        plt.close(fig)
        
        return True
        
    except Exception as e:
        print(f"Erreur génération graphique croisement: {e}")
        return False


def generate_crossing_heatmap(
    crossing_analysis: Dict[str, Any],
    output_path: str,
    title: str = "Crossing Heatmap: Hours × Critical Segments",
) -> bool:
    """
    Génère une heatmap du croisement temporel-spatial.
    
    Args:
        crossing_analysis: Résultat de cross_temporal_spatial_analysis
        output_path: Chemin de sortie pour le PNG
        title: Titre du graphique
    
    Returns:
        True si succès, False sinon
    """
    if not MATPLOTLIB_AVAILABLE:
        return False
    
    try:
        import numpy as np
        
        crossing_results = crossing_analysis.get("crossing_results", [])
        
        if not crossing_results:
            return False
        
        # Construire matrice heure × segment
        hours_set = sorted(set(r.get("hour", 0) for r in crossing_results))
        segments_set = sorted(set(r.get("segment_id", "N/A") for r in crossing_results))[:15]
        
        if not hours_set or not segments_set:
            return False
        
        # Matrice de chute de pression
        matrix = np.zeros((len(segments_set), len(hours_set)))
        
        for result in crossing_results:
            hour = result.get("hour", 0)
            segment = result.get("segment_id", "N/A")
            delta_p = result.get("segment_delta_p", 0)
            
            if segment in segments_set and hour in hours_set:
                h_idx = hours_set.index(hour)
                s_idx = segments_set.index(segment)
                matrix[s_idx, h_idx] = max(matrix[s_idx, h_idx], delta_p)
        
        # Créer le layout flexible
        from core.plot_layout import create_flexible_figure
        axes_dict = create_flexible_figure(profile="STANDARD", figsize=(14, 8))
        fig = axes_dict["fig"]
        ax = axes_dict["map"]
        ax_head = axes_dict.get("header")
        ax_foot = axes_dict.get("footer")
        
        im = ax.imshow(matrix, cmap='YlOrRd', aspect='auto', interpolation='nearest')
        
        # Axes
        ax.set_xticks(range(len(hours_set)))
        ax.set_xticklabels([f"H{h:.0f}" for h in hours_set], rotation=45, ha='right')
        ax.set_yticks(range(len(segments_set)))
        ax.set_yticklabels(segments_set, fontsize=9)
        
        ax.set_xlabel('Hour', fontsize=12, fontweight='bold')
        ax.set_ylabel('Segment', fontsize=12, fontweight='bold')
        ax.set_title(title, fontsize=14, fontweight='bold', pad=20)
        
        # Colorbar
        cbar = plt.colorbar(im, ax=ax, label='Pressure Drop ΔP (m)')
        cbar.ax.tick_params(labelsize=10)
        
        # Annotations valeurs
        for i in range(len(segments_set)):
            for j in range(len(hours_set)):
                val = matrix[i, j]
                if val > 0:
                    color = 'white' if val > matrix.max() * 0.6 else 'black'
                    ax.text(j, i, f'{val:.1f}', ha='center', va='center',
                           color=color, fontsize=8, fontweight='bold')
        
        # Gestion Titre & Branding
        if ax_head:
            ax_head.text(0.5, 0.5, title.upper(), ha='center', va='center', fontsize=13, fontweight='bold', transform=ax_head.transAxes)
        else:
            ax.set_title(title, fontsize=14, fontweight='bold', pad=20)

        if ax_foot:
            add_branding_header(fig, ax=ax_foot)
        else:
            add_branding_header(fig, ax)
            
        fig.savefig(output_path, dpi=200, facecolor='white', bbox_inches='tight')
        plt.close(fig)
        
        return True
        
    except Exception as e:
        print(f"Erreur génération heatmap croisement: {e}")
        return False

