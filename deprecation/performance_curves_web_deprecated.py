"""
Fonctions orphelines déplacées depuis web_core/performance_curves_web.py

Raison: generate_pressure_velocity_curves est une version web simplifiée,
remplacée par _generate_time_series_curves dans web_simulation_pipeline.py.
generate_pressure_heatmap reste active (non déplacée).
Audit: 2026-03-29
"""
import matplotlib
matplotlib.use('Agg')

import matplotlib.pyplot as plt
from pathlib import Path


def generate_pressure_velocity_curves(simulation_results, project_path):
    """Génère les courbes pression/vitesse comme dans le desktop (version simplifiée)."""
    from core.branding import AUTHOR_NAME, PROGRAM_NAME
    from core.plot_layout import apply_standard_layout, tighten_axes

    try:
        signature = f"{PROGRAM_NAME} | {AUTHOR_NAME}"
        pressures = simulation_results.get("pressures", [25.0, 30.0, 20.0, 35.0, 22.0])
        velocities = simulation_results.get("velocities", [0.5, 1.2, 0.8, 0.3, 1.5])

        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8))

        ax1.plot(pressures, 'b-o', linewidth=2, markersize=6, label='Pressure (m)')
        ax1.set_title('Pressure trend by node', fontweight='bold')
        ax1.set_xlabel('Simulation time (h)')
        ax1.set_ylabel('Pressure (m)')
        ax1.grid(True, alpha=0.3)
        tighten_axes(ax1)
        ax1.legend()

        ax2.plot(velocities, 'r-s', linewidth=2, markersize=6, label='Velocity (m/s)')
        ax2.set_title('Velocity trend by link', fontweight='bold')
        ax2.set_xlabel('Simulation time (h)')
        ax2.set_ylabel('Velocity (m/s)')
        ax2.grid(True, alpha=0.3)
        tighten_axes(ax2)
        ax2.legend()

        fig.text(0.012, 0.012, signature, ha='left', va='bottom', fontsize=8.5, color='#6b7280')
        plt.tight_layout(rect=(0.0, 0.04, 1.0, 0.985))

        curves_dir = Path(project_path) / 'outputs' / 'courbes' / 'pression_vitesse'
        curves_dir.mkdir(parents=True, exist_ok=True)

        curve_file = curves_dir / 'comparatif_pressions_jonctions.png'
        apply_standard_layout(fig)
        plt.savefig(curve_file, dpi=150)

        combined_file = curves_dir / 'equilibre_zones_pression_vitesse.png'
        apply_standard_layout(fig)
        plt.savefig(combined_file, dpi=150)

        plt.close()

        csv_file = curves_dir / 'index_pression_vitesse.csv'
        with open(csv_file, 'w', newline='') as f:
            f.write('Noeud,Pression,Vitesse\n')
            for i in range(min(len(pressures), len(velocities))):
                f.write(f'J{i+1},{pressures[i]},{velocities[i]}\n')

        return {
            "pressure_curve": str(curve_file),
            "velocity_curve": str(curve_file),
            "combined_curve": str(combined_file),
            "data_csv": str(csv_file),
            "points_count": len(pressures)
        }

    except Exception as e:
        return {"pressure_curve": "error", "velocity_curve": "error", "error": str(e)}
