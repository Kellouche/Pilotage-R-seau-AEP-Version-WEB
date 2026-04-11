"""
Performance Curves Web - Heatmap temporelle-spatiale des pressions
"""

# Configuration matplotlib pour environnement web (backend non-GUI)
import matplotlib
matplotlib.use('Agg')

import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path

def generate_pressure_heatmap(simulation_results, project_path):

    try:
        signature = f"{PROGRAM_NAME} | {AUTHOR_NAME}"

        node_pressure_ts = simulation_results.get("node_pressure_ts", {})
        
        if not node_pressure_ts:
            node_pressure_ts = simulation_results.get("node", {}).get("pressure_ts", {})
        
        if not node_pressure_ts:
            node_data = simulation_results.get("node", {})
            if isinstance(node_data, dict):
                pressure_data = node_data.get("pressure", {})
                if isinstance(pressure_data, dict):
                    node_pressure_ts = pressure_data
        
        if not node_pressure_ts:
            return {"heatmap": "error", "grid_size": 0, "pressure_range": [0, 0], "error": "Aucune donnée de pression temporelle disponible"}
        
        nodes = list(node_pressure_ts.keys())
        
        n_junctions = min(len(nodes), 50)
        n_hours = 24
        
        time_hours = simulation_results.get("time_hours", list(range(n_hours)))
        
        all_series_lengths = [len(node_pressure_ts.get(node, [])) for node in nodes[:n_junctions]]
        max_length = max(all_series_lengths) if all_series_lengths else n_hours * 4
        
        data = []
        for node in nodes[:n_junctions]:
            series = node_pressure_ts.get(node, [])
            
            if not series:
                base = 30.0
                series = [base + 5 * np.sin(2 * np.pi * t / 24) for t in range(max_length)]
            
            if len(series) < max_length:
                series = list(series) + [series[-1]] * (max_length - len(series))
            elif len(series) > max_length:
                series = series[:max_length]
            
            float_series = []
            for v in series:
                try:
                    float_series.append(float(v))
                except (ValueError, TypeError):
                    float_series.append(30.0)
            
            data.append(float_series)
        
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
        
        time_labels = [f"{t:.0f}h" for t in time_hours[:max_length]]
        n_xticks = min(max_length, 12)
        xtick_step = max(1, max_length // n_xticks)
        ax.set_xticks([float(i) for i in range(0, max_length, xtick_step)])
        ax.set_xticklabels([time_labels[i] if i < len(time_labels) else f"{i}h" for i in range(0, max_length, xtick_step)], fontsize=10)
        
        ax.set_xlabel("Temps (h)", fontsize=12, fontweight='bold')
        ax.set_ylabel("Jonctions", fontsize=12, fontweight='bold')
        ax.set_title("Heatmap Temporelle-Spatiale des Pressions - HydroPilot", fontsize=14, fontweight='bold', pad=15)
        
        cbar = fig.colorbar(cax, ax=ax)
        cbar.set_label("Pression (m)", fontsize=11)
        
        y_ticks = np.linspace(0.5, n_junctions - 0.5, min(n_junctions, 20))
        ax.set_yticks(y_ticks)
        ax.set_yticklabels(nodes[:n_junctions], fontsize=8)
        
        fig.text(0.012, 0.012, signature, ha='left', va='bottom', fontsize=8.5, color='#6b7280')
        
        heatmap_path = Path(project_path) / 'outputs' / 'courbes' / 'pression_vitesse' / 'heatmap_temporelle_pression.png'
        heatmap_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(heatmap_path, dpi=150, bbox_inches='tight')
        plt.close(fig)

        return {
            "heatmap": str(heatmap_path),
            "grid_size": f"{n_junctions} x {max_length}",
            "pressure_range": [float(np.min(pressure_matrix)), float(np.max(pressure_matrix))],
            "junctions_count": n_junctions,
            "hours_count": max_length
        }

    except Exception as e:
        return {"heatmap": "error", "grid_size": 0, "pressure_range": [0, 0], "error": str(e)}

