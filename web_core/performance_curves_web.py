"""
Performance Curves Web - Heatmap temporelle-spatiale des pressions
"""

# Configuration matplotlib pour environnement web (backend non-GUI)
import matplotlib
matplotlib.use('Agg')

import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path
from core.branding import AUTHOR_NAME, PROGRAM_NAME

def generate_pressure_heatmap(simulation_results, project_path):
    """
    Génère une heatmap temporelle-spatiale des pressions pour le croisement temporel-spatial.
    """
    try:
        signature = f"{PROGRAM_NAME} | {AUTHOR_NAME}"

        node_pressure_ts = simulation_results.get("node_pressure_ts", {})
        if not node_pressure_ts:
            node_pressure_ts = simulation_results.get("node", {}).get("pressure_ts", {})
        
        if not node_pressure_ts:
            return {"heatmap": "error", "error": "Aucune donnée de pression temporelle disponible"}
        
        nodes = list(node_pressure_ts.keys())
        n_junctions = min(len(nodes), 50)
        
        # Déterminer la longueur temporelle
        all_series_lengths = [len(node_pressure_ts.get(node, [])) for node in nodes[:n_junctions]]
        max_length = max(all_series_lengths) if all_series_lengths else 24
        
        data = []
        for node in nodes[:n_junctions]:
            series = node_pressure_ts.get(node, [])
            if not series:
                series = [30.0] * max_length
            if len(series) < max_length:
                series = list(series) + [series[-1]] * (max_length - len(series))
            else:
                series = series[:max_length]
            
            data.append([float(v) for v in series])
        
        pressure_matrix = np.array(data)
        
        fig, ax = plt.subplots(figsize=(12, 8))
        extent_tuple = (0.0, float(max_length), 0.0, float(n_junctions))
        cax = ax.imshow(
            pressure_matrix,
            aspect='auto',
            cmap='RdYlGn',
            extent=extent_tuple,
            origin='lower'
        )
        
        ax.set_xlabel("Temps (h)", fontsize=12, fontweight='bold')
        ax.set_ylabel("Jonctions", fontsize=12, fontweight='bold')
        ax.set_title("Croisement Temporel-Spatial des Pressions - HydroPilot", fontsize=14, fontweight='bold', pad=15)
        
        cbar = fig.colorbar(cax, ax=ax)
        cbar.set_label("Pression (m)", fontsize=11)
        
        y_ticks = np.linspace(0.5, n_junctions - 0.5, min(n_junctions, 20))
        ax.set_yticks(y_ticks)
        ax.set_yticklabels(nodes[:n_junctions], fontsize=8)
        
        fig.text(0.012, 0.012, signature, ha='left', va='bottom', fontsize=8.5, color='#6b7280')
        
        # Nom de fichier aligné avec la règle 4 du frontend : "croisement temporel spatial"
        heatmap_path = Path(project_path) / 'outputs' / 'courbes' / 'pression_vitesse' / 'heatmap_croisement_temporel_spatial.png'
        heatmap_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(heatmap_path, dpi=150, bbox_inches='tight')
        plt.close(fig)

        return {
            "heatmap": str(heatmap_path),
            "grid_size": f"{n_junctions} x {max_length}",
            "pressure_range": [float(np.min(pressure_matrix)), float(np.max(pressure_matrix))] if pressure_matrix.size > 0 else [0, 0]
        }

    except Exception as e:
        import traceback
        return {"heatmap": "error", "error": str(e), "traceback": traceback.format_exc()}
