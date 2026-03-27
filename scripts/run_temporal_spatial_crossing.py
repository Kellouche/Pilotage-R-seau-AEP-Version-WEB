#!/usr/bin/env python3
"""
Script CLI pour l'analyse de croisement temporel-spatial.

Usage:
    python scripts/run_temporal_spatial_crossing.py <project_dir> [--output report.txt]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ajouter le répertoire racine au path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.critical_crossing import (
    run_critical_crossing_analysis,
    export_temporal_spatial_report,
    DEFAULT_PRESSURE_MIN,
    DEFAULT_PRESSURE_MAX,
    DEFAULT_VELOCITY_MIN,
    DEFAULT_VELOCITY_MAX,
)


def main():
    parser = argparse.ArgumentParser(
        description="Analyse de croisement temporel-spatial pour un projet HydroPilot.",
    )
    parser.add_argument("project_dir", help="Chemin vers le répertoire du projet")
    parser.add_argument(
        "-o", "--output",
        help="Chemin du rapport de sortie (TXT)",
    )
    parser.add_argument(
        "--pressure-min",
        type=float,
        default=DEFAULT_PRESSURE_MIN,
        help=f"Seuil de pression minimale (défaut: {DEFAULT_PRESSURE_MIN}m)",
    )
    parser.add_argument(
        "--pressure-max",
        type=float,
        default=DEFAULT_PRESSURE_MAX,
        help=f"Seuil de pression maximale (défaut: {DEFAULT_PRESSURE_MAX}m)",
    )
    parser.add_argument(
        "--velocity-min",
        type=float,
        default=DEFAULT_VELOCITY_MIN,
        help=f"Seuil de vitesse minimale (défaut: {DEFAULT_VELOCITY_MIN}m/s)",
    )
    parser.add_argument(
        "--velocity-max",
        type=float,
        default=DEFAULT_VELOCITY_MAX,
        help=f"Seuil de vitesse maximale (défaut: {DEFAULT_VELOCITY_MAX}m/s)",
    )
    parser.add_argument(
        "--delta-p-threshold",
        type=float,
        default=5.0,
        help="Seuil de perte de charge critique (défaut: 5.0m)",
    )
    parser.add_argument(
        "--no-pump",
        action="store_true",
        help="Le réseau n'a pas de pompe pilotable",
    )
    parser.add_argument(
        "--pump-mode",
        choices=["onoff", "speed"],
        default="speed",
        help="Mode de contrôle pompe (défaut: speed)",
    )
    
    args = parser.parse_args()
    
    project_path = Path(args.project_dir)
    if not project_path.exists():
        print(f"Erreur: Projet introuvable: {args.project_dir}")
        sys.exit(1)
    
    print(f"Analyse de croisement temporel-spatial pour: {project_path.name}")
    print(f"Seuils pression: {args.pressure_min}m - {args.pressure_max}m")
    print(f"Seuils vitesse: {args.velocity_min}m/s - {args.velocity_max}m/s")
    print(f"Seuil ΔP critique: {args.delta_p_threshold}m")
    print()
    
    # Lancer l'analyse complète
    analysis = run_critical_crossing_analysis(
        str(project_path),
        pressure_min=args.pressure_min,
        pressure_max=args.pressure_max,
        velocity_min=args.velocity_min,
        velocity_max=args.velocity_max,
        has_pump=not args.no_pump,
        pump_mode=args.pump_mode,
        run_simulation=True,  # Forcer l'extraction pour avoir les données
    )
    
    # Extraire les résultats de croisement temporel-spatial
    ts_crossing = analysis.get("temporal_spatial_crossing", {})
    
    # Afficher les résultats
    print("=" * 60)
    print("RÉSULTATS DU CROISEMENT TEMPOREL-SPATIAL")
    print("=" * 60)
    
    print(f"\nHeures critiques identifiées: {ts_crossing.get('critical_hours', 0)}")
    print(f"Segments critiques identifiés: {ts_crossing.get('critical_segments', 0)}")
    
    crossing_results = ts_crossing.get("crossing_results", [])
    print(f"Croisements identifiés: {len(crossing_results)}")
    
    if crossing_results:
        print("\nTop 5 croisements par priorité:")
        for i, result in enumerate(crossing_results[:5], 1):
            print(f"  {i}. H{result['hour']:.1f} - {result['segment_id']}")
            print(f"     ΔP: {result['segment_delta_p']:.1f}m | {result['affected_nodes_count']} nœud(s)")
            print(f"     {result['diagnosis']['diagnosis'][:80]}...")
    
    print(f"\n{ts_crossing.get('summary', 'Résumé non disponible')}")
    
    # Exporter le rapport
    output_path = args.output
    if not output_path:
        output_path = str(project_path / "outputs" / "reports" / "temporal_spatial_crossing.txt")
    
    report_path = export_temporal_spatial_report(ts_crossing, output_path)
    print(f"\nRapport exporté: {report_path}")
    
    return analysis


if __name__ == "__main__":
    main()
