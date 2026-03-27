#!/usr/bin/env python3
"""
Script CLI pour l'analyse de croisement pression/vitesse.

Usage:
    python scripts/run_critical_crossing.py <project_dir> [--output report.txt]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ajouter le répertoire racine au path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.critical_crossing import (
    run_critical_crossing_analysis,
    export_crossing_report,
    DEFAULT_PRESSURE_MIN,
    DEFAULT_PRESSURE_MAX,
    DEFAULT_VELOCITY_MIN,
    DEFAULT_VELOCITY_MAX,
)


def main():
    parser = argparse.ArgumentParser(
        description="Analyse de croisement pression/vitesse pour un projet HydroPilot.",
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
    
    print(f"Analyse de croisement pour: {project_path.name}")
    print(f"Seuils pression: {args.pressure_min}m - {args.pressure_max}m")
    print(f"Seuils vitesse: {args.velocity_min}m/s - {args.velocity_max}m/s")
    print()
    
    # Lancer l'analyse
    analysis = run_critical_crossing_analysis(
        str(project_path),
        pressure_min=args.pressure_min,
        pressure_max=args.pressure_max,
        velocity_min=args.velocity_min,
        velocity_max=args.velocity_max,
        has_pump=not args.no_pump,
        pump_mode=args.pump_mode,
    )
    
    # Afficher les résultats
    print("=" * 60)
    print("RÉSULTATS DE L'ANALYSE")
    print("=" * 60)
    
    print(f"\nDonnées chargées:")
    print(f"  - Séries pression: {'Oui' if analysis['pressure_data_loaded'] else 'Non'}")
    print(f"  - Séries vitesse: {'Oui' if analysis['velocity_data_loaded'] else 'Non'}")
    print(f"  - Profils de chute: {analysis['profiles_loaded']} entrées")
    
    critical_hours = analysis.get("critical_hours", [])
    print(f"\nHeures critiques identifiées: {len(critical_hours)}")
    
    if critical_hours:
        print("\nTop 5 heures critiques:")
        for ch in critical_hours[:5]:
            print(f"  H{ch['hour']:.1f} - Score: {ch['total_score']}")
            if ch["under_pressure_nodes"]:
                print(f"    Sous-pression: {len(ch['under_pressure_nodes'])} nœuds")
            if ch["over_pressure_nodes"]:
                print(f"    Surpression: {len(ch['over_pressure_nodes'])} nœuds")
            if ch["velocity_severity"] > 0:
                print(f"    Problèmes vitesse: {ch['velocity_severity']}")
    
    # Consignes
    instructions = analysis.get("operating_instructions", {}).get("instructions", [])
    print(f"\nConsignes d'exploitation générées: {len(instructions)}")
    
    for inst in instructions[:3]:
        print(f"\n  PLAGE {inst['time_range']} (sévérité: {inst['severity']}):")
        print(f"    Pression: {inst['pressure_instruction'][:80]}...")
        print(f"    Énergie: {inst['energy_instruction'][:80]}...")
    
    # Exporter le rapport
    output_path = args.output
    if not output_path:
        output_path = str(project_path / "outputs" / "reports" / "crossing_report.txt")
    
    report_path = export_crossing_report(analysis, output_path)
    print(f"\nRapport exporté: {report_path}")
    
    return analysis


if __name__ == "__main__":
    main()
